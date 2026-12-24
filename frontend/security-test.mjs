import assert from "node:assert/strict";
import {safeUrl} from "./src/api.ts";
import {createElement} from "react";
import {renderToStaticMarkup} from "react-dom/server";
for(const u of ["javascript:alert(1)","JaVaScRiPt:alert(1)","data:text/html,test","file:///etc/passwd","//example.org","https://user:pass@example.org","https://@example.org","https:///bad","https://example.org\\evil","\njava\tscript:alert(1)"]){
 assert.equal(safeUrl(u),undefined,u);
}
assert.equal(safeUrl("https://example.org/a"),"https://example.org/a");
const html=renderToStaticMarkup(createElement("p",null,"<img src=x onerror=alert(1)>"));
assert(!html.includes("<img") && html.includes("&lt;img"));
console.log("Passed 11 link cases and React text escaping (SSR).");
