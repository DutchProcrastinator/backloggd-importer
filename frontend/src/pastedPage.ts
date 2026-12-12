// SPDX-License-Identifier: GPL-3.0-or-later

const APP_LINK = /(?:(?:store\.steampowered|steamcommunity)\.com\/(?:agecheck\/)?app|s\.team\/a)\/\d+/i;
const MARKUP_LINK = /<a\s[^>]*href=/i;

/**
 * The text to read games from if the clipboard holds a web page, else null.
 *
 * A page is either HTML source, or a copy of a rendered page whose Steam links sit behind
 * other text. A typed or copied list shows its URLs, so it stays in the titles box.
 */
export function pastedPage(clipboard: DataTransfer): string | null {
  const plain = clipboard.getData("text/plain");
  if (MARKUP_LINK.test(plain) && APP_LINK.test(plain)) return plain;
  const html = clipboard.getData("text/html");
  return APP_LINK.test(html) && !APP_LINK.test(plain) ? html : null;
}
