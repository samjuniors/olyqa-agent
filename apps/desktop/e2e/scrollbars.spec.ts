import { type MockBackendFixture, setupMockBackend, waitForAppReady } from './fixtures'
import { expect, test } from './test'

let fixture: MockBackendFixture | null = null

test.beforeAll(async () => {
  fixture = await setupMockBackend()
  await waitForAppReady(fixture)
})

test.afterAll(async () => {
  await fixture?.cleanup()
  fixture = null
})

test('a scrollbar appears with the pointer and reacts when it is on the thumb', async () => {
  const page = fixture!.page

  // A scroller with no classes of its own: the look must come from the app, not the call site.
  await page.evaluate(() => {
    const port = document.createElement('div')

    port.style.cssText =
      'position:fixed;top:80px;left:400px;width:200px;height:200px;overflow-y:auto;z-index:99999;background:var(--ui-bg-editor)'
    port.append(Object.assign(document.createElement('div'), { style: 'height:2000px' }))
    document.body.append(port)
  })

  // One pixel on the middle of the thumb. Whole-page shots only: a clipped one drops the hover.
  const thumb = async () =>
    page.evaluate(
      async png => {
        const bytes = Uint8Array.from(atob(png), char => char.charCodeAt(0))
        const bitmap = await createImageBitmap(new Blob([bytes]))
        const context = new OffscreenCanvas(bitmap.width, bitmap.height).getContext('2d')!

        context.drawImage(bitmap, 0, 0)

        const scale = bitmap.width / innerWidth

        return context.getImageData(595 * scale, 95 * scale, 1, 1).data.join()
      },
      (await page.screenshot()).toString('base64')
    )

  await page.mouse.move(900, 700)
  const rest = await thumb()
  await page.mouse.move(450, 200)
  await expect.poll(thumb).not.toBe(rest)
  const near = await thumb()
  await page.mouse.move(595, 90)
  await expect.poll(thumb).not.toBe(near)
  await page.mouse.move(900, 700)
  await expect.poll(thumb).toBe(rest)

  // Either standard property makes Chromium drop the thumb styles, hover included.
  const overridden = await page.evaluate(() =>
    [...document.querySelectorAll('body *')]
      .filter(el => /auto|scroll/.test(getComputedStyle(el).overflow))
      .filter(el => getComputedStyle(el).scrollbarColor !== 'auto' || getComputedStyle(el).scrollbarWidth === 'thin')
      .map(el => `${el.tagName}.${el.className}`)
  )

  expect(overridden).toEqual([])
})
