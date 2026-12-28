// Turns dates, amounts and codes into words.

export const LEVELS = { strong: "Strong match", partial: "Partial match", gap: "Gap" };
export const IMPORTANCE = { must: "Must-have", nice: "Nice to have" };

const asDate = (day) => new Date(day + "T00:00"); // midnight here, not in London

export const shortDay = (day) => asDate(day).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
export const longDay = (day) =>
  asDate(day).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

export function today() {
  const now = new Date();
  const two = (number) => String(number).padStart(2, "0");
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

// Small amounts need more decimals: $0.0021, but $1.25
export function money(amount) {
  if (amount >= 0.1 || amount === 0) return "$" + amount.toFixed(2);
  return "$" + Math.max(amount, 0.0001).toFixed(4);
}

export const count = (number, one, many = one + "s") => `${number} ${number === 1 ? one : many}`;
export const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
export const joined = (parts, by = ", ") => parts.filter(Boolean).join(by);

// Compare two sentences word by word: [{ words: "Built a", kind: "same" | "old" | "new" }, ...]
export function wordChanges(before, after) {
  const a = before.split(/\s+/);
  const b = after.split(/\s+/);
  // same[i][j] = how many words are shared, in order, by a from word i on and b from word j on
  const same = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      same[i][j] = a[i] === b[j] ? same[i + 1][j + 1] + 1 : Math.max(same[i + 1][j], same[i][j + 1]);

  const parts = [];
  const add = (kind, word) => {
    const last = parts.at(-1);
    if (last?.kind === kind) last.words += " " + word;
    else parts.push({ kind, words: word });
  };
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      add("same", a[i]);
      i++;
      j++;
    } else if (i < a.length && (j === b.length || same[i + 1][j] >= same[i][j + 1])) add("old", a[i++]);
    else add("new", b[j++]);
  }
  return parts;
}
