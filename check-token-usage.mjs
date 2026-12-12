import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto('http://127.0.0.1:8000/token-usage', { waitUntil: 'domcontentloaded', timeout: 30000 });
await page.waitForTimeout(2000);

// Check for white boxes and text visibility
const issues = await page.evaluate(() => {
  const results = {
    whiteBoxes: [],
    lowContrastText: [],
    elements: []
  };
  
  // Find all elements with white/light backgrounds
  const allElements = document.querySelectorAll('*');
  allElements.forEach(el => {
    const style = window.getComputedStyle(el);
    const bg = style.backgroundColor;
    const color = style.color;
    const tagName = el.tagName.toLowerCase();
    
    // Check for white/light backgrounds
    if (bg && (bg.includes('255, 255, 255') || bg.includes('rgb(255') || bg === 'white' || bg === '#ffffff' || bg === '#fff')) {
      results.whiteBoxes.push({
        tag: tagName,
        class: el.className,
        bg: bg,
        color: color,
        text: el.textContent?.substring(0, 50)
      });
    }
    
    // Check for very light backgrounds
    if (bg && bg.startsWith('rgb(')) {
      const match = bg.match(/rgb\((\d+),\s*(\d+),\s*(\d+)\)/);
      if (match) {
        const [, r, g, b] = match.map(Number);
        const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
        if (luminance > 0.8 && tagName !== 'html' && tagName !== 'body') {
          results.whiteBoxes.push({
            tag: tagName,
            class: el.className,
            bg: bg,
            color: color,
            luminance: luminance.toFixed(2),
            text: el.textContent?.substring(0, 50)
          });
        }
      }
    }
    
    // Check text contrast
    if (color && color.startsWith('rgb(')) {
      const match = color.match(/rgb\((\d+),\s*(\d+),\s*(\d+)\)/);
      if (match) {
        const [, r, g, b] = match.map(Number);
        const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
        // If text is very light on light background or very dark on dark background
        if (luminance > 0.7 || luminance < 0.2) {
          const parentBg = window.getComputedStyle(el.parentElement).backgroundColor;
          results.lowContrastText.push({
            tag: tagName,
            class: el.className,
            color: color,
            luminance: luminance.toFixed(2),
            parentBg: parentBg,
            text: el.textContent?.substring(0, 50)
          });
        }
      }
    }
  });
  
  return results;
});

console.log('=== WHITE BOXES ===');
issues.whiteBoxes.slice(0, 20).forEach(w => console.log(JSON.stringify(w, null, 2)));

console.log('\n=== LOW CONTRAST TEXT ===');
issues.lowContrastText.slice(0, 20).forEach(w => console.log(JSON.stringify(w, null, 2)));

await page.screenshot({ path: '/tmp/token-usage-debug.png', fullPage: true });
console.log('\nScreenshot saved to /tmp/token-usage-debug.png');
await browser.close();
