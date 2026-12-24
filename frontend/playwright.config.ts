import {defineConfig,devices} from "@playwright/test";
const executablePath=process.env.CHROMIUM_EXECUTABLE;
export default defineConfig({
 testDir:"./tests",
 fullyParallel:false,
 workers:1,
 retries:0,
 timeout:30000,
 reporter:[["list"],["html",{open:"never"}]],
 use:{baseURL:process.env.OBS_BASE_URL||"http://127.0.0.1:8080",trace:"retain-on-failure",screenshot:"only-on-failure",
   launchOptions:executablePath?{executablePath}:{}},
 projects:[{name:"desktop",use:{...devices["Desktop Chrome"]}},{name:"mobile",use:{...devices["Pixel 7"],defaultBrowserType:"chromium"}}]
});
