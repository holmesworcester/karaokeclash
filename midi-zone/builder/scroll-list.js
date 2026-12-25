// Keep the full result order, but add DOM rows only when the reader approaches the end.
export function scrollList(list, sentinel, makeRow, root = null) {
  let rows = [],
    shown = 0;
  const step = 60;
  const observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) append();
    },
    { root, rootMargin: '300px 0px' },
  );
  function append() {
    const fragment = document.createDocumentFragment();
    for (const row of rows.slice(shown, shown + step)) fragment.append(makeRow(row));
    shown += fragment.childElementCount;
    list.append(fragment);
    sentinel.hidden = shown >= rows.length;
    observer.unobserve(sentinel);
    if (!sentinel.hidden) observer.observe(sentinel);
  }
  function reset(value, preserveDepth = false) {
    const depth = preserveDepth ? shown : 0;
    rows = value;
    shown = 0;
    list.replaceChildren();
    do {
      append();
    } while (shown < Math.min(depth, rows.length));
  }
  return { reset, append };
}
