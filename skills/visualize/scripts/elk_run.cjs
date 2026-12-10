// Reads an ELK graph (JSON) on stdin, writes the laid-out graph (JSON) to stdout.
// Called by layout.py; elk.bundled.js lives in ../.renderer (built by setup.sh).
const path = require("path");
const ELK = require(path.join(__dirname, "..", ".renderer", "elk.bundled.js"));
let buf = "";
process.stdin.on("data", (c) => (buf += c));
process.stdin.on("end", async () => {
  try {
    const out = await new ELK().layout(JSON.parse(buf));
    process.stdout.write(JSON.stringify(out));
  } catch (e) {
    process.stderr.write("elk: " + (e && e.message ? e.message : String(e)) + "\n");
    process.exit(1);
  }
});
