// Loaded before the Next.js server (see Dockerfile). Next.js forwards an X-Forwarded-For header exactly as the
// browser sent it, so anyone could pose as another address and avoid the sign-in limits. This appends the address
// that really connected, as reverse proxies do; the API then trusts only the entries added by known proxies.
// eslint-disable-next-line @typescript-eslint/no-require-imports -- loaded with node --require, so it has to be CommonJS
const { Server } = require("node:http");

const emit = Server.prototype.emit;
Server.prototype.emit = function (event, req, ...rest) {
  if (event === "request" && req.socket?.remoteAddress) {
    const claimed = req.headers["x-forwarded-for"];
    const actual = req.socket.remoteAddress.replace(/^::ffff:/, "");
    req.headers["x-forwarded-for"] = claimed ? `${claimed}, ${actual}` : actual;
  }
  return emit.call(this, event, req, ...rest);
};
