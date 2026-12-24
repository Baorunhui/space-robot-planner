"""Explicit per-process rclpy adapter for the local Curiosity RTX session."""
import math
import os
import threading
from collections import OrderedDict

from .api import Feedback, JOINTS, _current, check, named


def nanos(stamp):
    return stamp.sec*10**9 + stamp.nanosec


class Session(Feedback):
    def __init__(self, domain, scene):
        super().__init__(scene, "ros")
        check(os.getenv("ROS_LOCALHOST_ONLY") == "1" and str(domain) == os.getenv("ROS_DOMAIN_ID")
              and 0 <= int(domain) <= 99, "INTERLOCK", "select local ROS domain explicitly")
        self.domain = int(domain)
        self.pending, self.images = OrderedDict(), OrderedDict()
        self.sequence = 0
        self.thread = self.executor = None

    def __enter__(self):
        import rclpy
        from rclpy.context import Context
        from rclpy.executors import SingleThreadedExecutor
        from sensor_msgs.msg import JointState, Image, CameraInfo
        from nav_msgs.msg import Odometry
        from rosgraph_msgs.msg import Clock
        from std_srvs.srv import Empty

        self.ros = Context()
        self.ros.init(args=[], domain_id=self.domain)
        try:
            self.node = node = rclpy.create_node("flight_devices_"+str(os.getpid()), context=self.ros)
            self.executor = SingleThreadedExecutor(context=self.ros)
            self.executor.add_node(node)
            self.topics = []

            def sub(msg, path, key, depth=10):
                self.topics.append(path)
                node.create_subscription(msg, path, lambda m: self.receive(key, m), depth)

            sub(Clock, "/clock", "clock")
            sub(JointState, "/arm_targets", "targets")
            sub(JointState, "/joint_states", "actual")
            sub(Odometry, "/odom", "odom")
            for eye in ("left", "right"):
                for kind, msg in (("camera_info", CameraInfo), ("image_raw", Image)):
                    sub(msg, f"/stereo/{eye}/{kind}", (eye, kind), 4)
            self.publisher = node.create_publisher(JointState, "/arm_joint_state_controller/commands", 10)
            self.services = {key: node.create_client(Empty, path) for key, path in
                             (("deployed", "/open_arm"), ("stowed", "/close_arm"))}
            self.thread = threading.Thread(target=self.spin, daemon=True)
            self.thread.start()
            self.token = _current.set(self)
            return self
        except BaseException:
            self.close()
            raise

    def spin(self):
        try:
            self.executor.spin()
        except Exception as exc:
            self.fail(str(exc))

    def close(self):
        if self.executor:
            self.executor.shutdown(timeout_sec=2.)
        if self.thread:
            self.thread.join(2)
        if self.node:
            self.node.destroy_node()
        if self.ros.ok():
            self.ros.shutdown()

    def __exit__(self, *_):
        _current.reset(self.token)
        self.close()

    def receive(self, key, msg):
        with self.cv:
            try:
                stamp = nanos(msg.clock if key == "clock" else msg.header.stamp)
                if isinstance(key, tuple):
                    eye, kind = key
                    check(msg.header.frame_id == eye+"_camera_optical_frame", "DEVICE_LOST", "optical frame")
                    entry = self.images.setdefault(stamp, {})
                    entry[key] = msg
                    while len(self.images) > 5:
                        self.images.popitem(last=False)
                    if len(entry) == 4:
                        self.sequence += 1
                        entry["seq"] = self.sequence
                        self.camera = dict(stamp_ns=stamp, frame_seq=self.sequence,
                                           received_mono_s=self.now(), source="ros")
                        self.cv.notify_all()
                    return
                if key == "clock":
                    check(self.last_clock is None or stamp >= self.last_clock, "DEVICE_LOST", "clock reset")
                    self.last_clock = stamp
                    value = stamp
                elif key == "odom":
                    check((msg.header.frame_id, msg.child_frame_id) == ("world", "rover"),
                          "DEVICE_LOST", "unexpected odometry frames")
                    pose, v = msg.pose.pose, msg.twist.twist
                    q = pose.orientation
                    yaw = math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))
                    value = pose.position.x, pose.position.y, yaw, v.linear.x, v.angular.z
                else:
                    value = named(msg.name, msg.position)
                row = self.pending.setdefault(stamp, {"first": self.now()})
                row[key] = value
                if len(row) == 5:
                    self.update(stamp, row["odom"], row["targets"], row["actual"], row["first"])
                    del self.pending[stamp]
                while len(self.pending) > 30:
                    self.pending.popitem(last=False)
            except Exception as exc:
                self.fail(str(exc))

    def unique(self):
        for topic in self.topics:
            pubs = self.node.get_publishers_info_by_topic(topic)
            check(len(pubs) == 1 and pubs[0].node_name == "curiosity_live", "INTERLOCK",
                  "missing or conflicting source: "+topic)

    def ready(self, timeout=20):
        end = self.now()+timeout
        # Re-entering ready() after a drive must not reuse the initial stop.
        after = self.snapshot()["stamp_ns"]
        if after is None:
            after = -1
        while True:
            self.next_sample(after, end, lambda: False)
            row = self.snapshot()
            after = row["stamp_ns"]
            if (row["fresh"] and row["stopped_ms"] >= 600 and row["camera"]
                    and row["camera"]["fresh"] and all(
                        client.service_is_ready() for client in self.services.values())):
                self.unique()
                latest = self.snapshot()
                if latest["fresh"] and latest["stopped_ms"] >= 600 and latest["camera"]["fresh"]:
                    return latest

    def send(self, target, q, cancelled):
        from std_srvs.srv import Empty
        from sensor_msgs.msg import JointState

        self.unique()
        check(not cancelled(), "CANCELLED", "before send")
        if "preset" in target:
            client = self.services[target["preset"]]
            check(client.service_is_ready(), "DEVICE_LOST", "preset service offline")
            future = client.call_async(Empty.Request())
            deadline = self.now()+3
            with self.cv:
                while not future.done():
                    check(not cancelled(), "CANCELLED", "waiting for preset")
                    check(self.now() < deadline, "TIMEOUT", "preset acknowledgement")
                    self.cv.wait(.04)
            future.result()
        else:
            check(self.publisher.get_subscription_count() == 1, "DEVICE_LOST", "arm subscriber")
            self.publisher.publish(JointState(name=list(JOINTS), position=[float(x) for x in q]))

    def trigger(self):
        self.unique()
        with self.cv:
            return dict(trigger_ns=max(self.last_clock, max(self.images, default=-1)), after_seq=self.sequence)

    def pair(self, trigger, cancelled, timeout=8):
        deadline = self.now()+timeout
        with self.cv:
            while True:
                check(not cancelled(), "CANCELLED", "capture cancelled")
                check(self.snapshot()["fresh"], "STALE_STATE", "clock lost")
                check(self.now() < deadline, "TIMEOUT", "no new synchronized pair")
                for stamp, entry in self.images.items():
                    if stamp > trigger["trigger_ns"] and entry.get("seq", 0) > trigger["after_seq"]:
                        return entry["seq"], {eye: (entry[eye, "image_raw"], entry[eye, "camera_info"])
                                              for eye in ("left", "right")}
                self.cv.wait(.08)
