import {test, expect} from "@playwright/test";
import {readFile} from "node:fs/promises";
test("catalogue search, filters, evidence and navigation",async({page})=>{
 const errors:string[]=[];page.on("pageerror",e=>errors.push(e.message));
 await page.goto("/");
 await expect(page.getByRole("heading",{name:"Track what survives."})).toBeVisible();
 await expect(page.getByText("845 matching records")).toBeVisible();
 await page.getByRole("button",{name:"Browse evidence"}).click();
 await expect(page.getByText("7 matching records")).toBeVisible();
 await page.getByPlaceholder("Title, publisher, platform or notes…").fill("The Crew 2");
 await expect(page.getByText("1 matching records")).toBeVisible();
 await page.locator(".record").filter({hasText:"The Crew 2"}).click();
 const dialog=page.getByRole("dialog");
 await expect(dialog.getByRole("heading",{name:"The Crew 2",exact:true})).toBeVisible();
 await expect(dialog.getByText("Reviewed evidence",{exact:false}).first()).toBeVisible();
 await expect(dialog.getByText("Offline mode released",{exact:false})).toBeVisible();
 await dialog.getByRole("button",{name:"Close record"}).click();
 await expect(dialog).not.toBeVisible();
 await page.getByRole("button",{name:"Methodology",exact:true}).click();
 await expect(page.getByRole("heading",{name:"How to read this catalogue"})).toBeVisible();
 expect(errors).toEqual([]);
});
test("public JSON download, manifest, and private path isolation",async({page,request})=>{
 await page.goto("/");
 await page.getByRole("button",{name:"Open data"}).click();
 const [download]=await Promise.all([page.waitForEvent("download"),page.getByRole("link",{name:/Download JSON/}).click()]);
 expect(download.suggestedFilename()).toBe("preservation-catalog.json");
 const file=await download.path();const json=JSON.parse(await readFile(file!,"utf8"));
 expect(json.records).toHaveLength(845);expect(json.profiles).toHaveLength(845);
 expect(json.review_queue).toBeUndefined();
 expect(json.manifest.license).toBe("CC-BY-SA-4.0");
 const privateFile=await request.get("/pipeline/data/tracker.sqlite");
 expect(privateFile.status()).toBe(404);
 const privateRoute=await request.get("/api/v1/private-review-queue");
 expect(privateRoute.status()).toBe(404);
});
test("hostile imported API strings remain text and unsafe links stay inert",async({page})=>{
 const payload='<img src=x onerror="window.__obsInjected=1">';
 await page.route("**/api/v1/records?*",async route=>{
  const response=await route.fetch();const body=await response.json();
  if(body.items?.length) body.items[0].title=payload;
  await route.fulfill({response,json:body});
 });
 await page.route("**/api/v1/records/*",async route=>{
  const response=await route.fetch();const body=await response.json();
  body.record.title=payload;body.record.source_notes=payload;
  body.record.source_url="javascript:window.__obsInjected=1";
  await route.fulfill({response,json:body});
 });
 await page.goto("/");
 await expect(page.locator(".record").first()).toContainText(payload);
 await page.locator(".record").first().click();
 await expect(page.getByRole("dialog").getByRole("heading",{name:payload,exact:true})).toBeVisible();
 await expect(page.getByRole("dialog").getByText(payload,{exact:true})).toHaveCount(2);
 expect(await page.locator("img[src=x]").count()).toBe(0);
 expect(await page.locator("a[href^='javascript:']").count()).toBe(0);
 expect(await page.evaluate(()=>Reflect.get(window,"__obsInjected"))).toBeUndefined();
});
test("browser enforces CSP against an inline script",async({page})=>{
 const response=await page.goto("/");
 expect(response?.headers()["content-security-policy"]).toContain("script-src 'self'");
 await page.evaluate(()=>{
  const script=document.createElement("script");script.textContent="window.__obsCspBypass=1";document.head.appendChild(script);
 });
 expect(await page.evaluate(()=>Reflect.get(window,"__obsCspBypass"))).toBeUndefined();
 expect(response?.headers()["x-content-type-options"]).toBe("nosniff");
 expect(response?.headers()["x-frame-options"]).toBe("DENY");
});
test("responsive layout stays inside the viewport",async({page})=>{
 await page.goto("/");
 await expect(page.locator(".record").first()).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth+1)).toBeTruthy();
});
