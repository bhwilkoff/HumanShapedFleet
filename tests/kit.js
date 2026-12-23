// The page is the template's fleet-plugin/kit/page/, found the way tools/_kit.py finds the kit.
const { execFileSync } = require("node:child_process");
const path = require("node:path");

const ask = "import sys; sys.path.insert(0, sys.argv[1]); import _kit; print(_kit.kit())";
const kit = execFileSync("python3", ["-c", ask, path.join(__dirname, "..", "tools")], { encoding: "utf8" }).trim();
const page = path.join(kit, "page");
module.exports = { page, fleet: () => require(path.join(page, "fleet.js")) };
