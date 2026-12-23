// The page is the template's fleet-plugin/kit/page/. FLEET_KIT names the kit; else tools/_kit.py's copy.
const os = require("node:os");
const path = require("node:path");

const kit = process.env.FLEET_KIT || path.join(os.homedir(), ".cache", "hsfleet-kit", "fleet-plugin", "kit");
const page = path.join(path.resolve(kit), "page");
module.exports = { page, fleet: () => require(path.join(page, "fleet.js")) };
