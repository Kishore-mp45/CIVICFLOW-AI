/** Page numbers to show: the first, the last, and the neighbours of the current page. */
export function pageWindow(page, pageCount) {
  const wanted = new Set([1, pageCount, page - 1, page, page + 1])
  const numbers = [...wanted].filter((n) => n >= 1 && n <= pageCount).sort((a, b) => a - b)
  const items = []
  numbers.forEach((n, index) => {
    if (index > 0 && n - numbers[index - 1] > 1) items.push({ type: 'gap', key: `gap-${n}` })
    items.push({ type: 'page', number: n, key: `page-${n}` })
  })
  return items
}
