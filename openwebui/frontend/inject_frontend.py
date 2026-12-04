from pathlib import Path

index = Path("/app/build/index.html")
text = index.read_text(encoding="utf-8")
marker = '<link rel="stylesheet" href="/flight-ui/flight-ui.css" />'
if marker not in text:
    text = text.replace("</head>", f"\t\t{marker}\n\t</head>")
    text = text.replace("</body>", '\t<script src="/flight-ui/flight-ui.js" defer></script>\n\t</body>')
index.write_text(text, encoding="utf-8")
