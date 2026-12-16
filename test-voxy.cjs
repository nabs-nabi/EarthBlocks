const {chromium}=require('playwright-core')
const server=require('child_process').spawn('runtime/python.exe',['-c','from app import app;app.run(port=18768)'],{stdio:'ignore',env:{...process.env,EARTHBLOCKS_PORT:'18768'}})
;(async()=>{
 let browser
 try{
 browser=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader']})
 const page=await browser.newPage()
 page.on('pageerror',e=>console.log(e.message))
 for(let i=0;i<40;i++){if(await fetch('http://127.0.0.1:18768/status').catch(()=>null))break;await new Promise(r=>setTimeout(r,150))};await page.goto('http://127.0.0.1:18768/',{waitUntil:'domcontentloaded'})
 await page.check('#voxy')
 if(!await page.evaluate(()=>settings().voxy)) throw Error('enable')
 await page.selectOption('#target','1.21.11')
 if(!await page.isDisabled('#voxy') || await page.evaluate(()=>settings().voxy))throw Error('legacy')
 await page.selectOption('#target','26.3')
 if(await page.isDisabled('#voxy'))throw Error('26.3')
 console.log('Voxy UI OK')
 }finally{server.kill();if(browser)await browser.close()}
})()
