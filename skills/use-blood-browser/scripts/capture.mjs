import {setTimeout as delay} from 'node:timers/promises'
import puppeteer from 'puppeteer-core'

const [url, output, click, expect] = process.argv.slice(2)
if (!url || !output || (click && !expect)) {
  throw new Error('Usage: node capture.mjs URL OUTPUT.png [CLICK_SELECTOR RESULT_SELECTOR]')
}

const browser = await puppeteer.connect({
  browserURL: 'http://127.0.0.1:9222',
  protocolTimeout: 30000,
})

try {
  const page = await browser.newPage()
  try {
    page.setDefaultTimeout(10000)
    await page.setViewport({width: 1280, height: 800})
    await page.goto(url, {waitUntil: 'load', timeout: 25000})
    if (click) {
      await page.waitForSelector(click, {visible: true})
      await page.click(click)
      await page.waitForSelector(expect, {visible: true})
    }
    const result = await page.$eval(expect || 'body', el => el.innerText.trim().slice(0, 200))
    // A visible element can still be fading in when CDP captures the frame.
    await delay(500)
    await page.screenshot({path: output})
    console.log(JSON.stringify({url: page.url(), title: await page.title(), result, output}))
  } finally {
    await page.close()
  }
} finally {
  await browser.disconnect()
}
