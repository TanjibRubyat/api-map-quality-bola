// Extension F only: the unchanged testbed plus one list endpoint per resource.
//
//   GET /api/<resource>   ->  the caller's own objects of that kind
//
// AuthProbe finds object ids through list endpoints, which the main testbed
// does not have. This file wraps target-api/src/app.js without changing it, so
// the main experiment is not affected. Local use only.

const path = require("path");
const API = path.join(__dirname, "..", "..", "target-api");
const express = require(path.join(API, "node_modules", "express"));
const app = require(path.join(API, "src", "app"));
const { requireAuth } = require(path.join(API, "src", "middleware", "auth"));
const store = require(path.join(API, "src", "data", "store"));
const { RESOURCES } = require(path.join(API, "src", "config", "resources"));

const server = express();
for (const r of RESOURCES) {
  server.get(`/api/${r.name}`, requireAuth, (req, res) => {
    const ownId = store.getOwned(req.user.id)[r.name];
    res.json([store.getObject(r.name, ownId)]);
  });
}
server.use(app);
server.listen(process.env.PORT || 3002, "127.0.0.1");
