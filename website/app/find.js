/* Which parts of a recording stand on their own as a clip: worked out from the words and how loud it got. */
const HOT = /^(no|way|what|wow|omg|god|insane|crazy|wait|bro|dude|clutch|yes|oh|run|stop|look|help|won|win|lost|dead|kill|killed|finally|never|best|worst|secret|important|literally|actually|holy|huge|impossible|unbelievable)$/i;
const WEAK = /^(and|so|but|or|because|then|like|um|uh|also|which)$/i;
const bare = w => w.replace(/[^\p{L}\p{M}\p{N}']/gu, "");
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

/* loudness every quarter second, as "how unusual is this": 0 is normal for this recording, 2 is a clear jump */
export function loudness(pcm, rate = 16000) {
  const n = Math.max(1, Math.floor(pcm.length / (rate / 4))), step = rate / 4, db = new Float32Array(n);
  for (let i = 0; i < n; i++) { let s = 0; for (let k = i * step, e = k + step; k < e; k++) s += pcm[k] * pcm[k]; db[i] = 10 * Math.log10(s / step + 1e-9); }
  const heard = [...db].filter(x => x > -55).sort((a, b) => a - b); if (!heard.length) return new Float32Array(n).fill(-3);
  const mid = heard[heard.length >> 1], dev = Math.max(2.5, heard[Math.floor(heard.length * .84)] - mid);
  return db.map(x => x <= -55 ? -3 : clamp((x - mid) / dev, -3, 4));
}

/* where to cut the sound into pieces of at most 28 seconds for the speech model: at the quietest moment */
export function pieces(z, seconds) {
  const out = []; let at = 0;
  while (at < seconds - .3) {
    if (seconds - at <= 28) { out.push([at, seconds]); break; }
    let best = at + 27, low = 9; for (let t = at + 18; t < at + 28; t += .25) { const v = z[Math.floor(t * 4)] ?? 0; if (v <= low) { low = v; best = t + .125; } }
    out.push([at, best]); at = best;
  }
  return out.map(([a, b]) => ({ a, b, quiet: Math.max(-3, ...z.slice(Math.floor(a * 4), Math.ceil(b * 4))) <= -2.9 }));
}

export function sentences(words) {
  const out = []; let cur = [];
  words.forEach((w, i) => { cur.push(i); const nx = words[i + 1], gap = nx ? nx.s - w.e : 9; if (/[.?!…।۔؟]["”']?$/.test(w.w) || gap > .9 || (cur.length > 18 && (gap > .25 || /,$/.test(w.w))) || cur.length > 30) { out.push(cur); cur = []; } });
  if (cur.length) out.push(cur);
  return out.map(ix => ({ from: ix[0], to: ix[ix.length - 1], s: words[ix[0]].s, e: words[ix[ix.length - 1]].e, text: ix.map(i => words[i].w).join(" ") }));
}

export function find(words, z, { count = 5, min = 12, max = 35, want = "", from = 0, to = Infinity } = {}) {
  if (!words.length) return [];
  const S = sentences(words), wants = want.toLowerCase().split(/[,\s]+/).filter(Boolean);
  for (const x of S) {
    const ws = words.slice(x.from, x.to + 1).map(w => bare(w.w).toLowerCase());
    x.peak = Math.max(0, ...z.slice(Math.floor(x.s * 4), Math.ceil(x.e * 4) + 1));
    x.hot = Math.min(2, ws.filter(w => HOT.test(w)).length * .5) + (/!/.test(x.text) ? 1 : 0) + (/\?/.test(x.text) ? .5 : 0) + (/clip (that|it)/i.test(x.text) ? 2 : 0) + wants.filter(q => ws.some(w => w.includes(q))).length * 3;
    x.heat = x.peak * .9 + x.hot - (/\b(welcome back|thanks? (you|for)|subscribe|see you|good ?bye)\b/i.test(x.text) ? 2 : 0);
  }
  const all = [];
  for (let i = 0; i < S.length; i++) for (let j = i; j < S.length; j++) {
    const len = S[j].e - S[i].s; if (len > max) break; if (len < min) continue;
    const part = S.slice(i, j + 1), heat = part.map(x => x.heat).sort((a, b) => b - a), top = heat[0] + (heat[1] || 0) * .5 + (heat[2] || 0) * .25;
    const said = part.reduce((n, x) => n + x.e - x.s, 0) / len, where = part.findIndex(x => x.heat === heat[0]) / part.length;
    const v = top + said * 1.5 + (where >= .25 ? .5 : 0) - (WEAK.test(bare(words[S[i].from].w)) ? .8 : 0) - (/[.?!…।۔؟]/.test(S[j].text.slice(-2)) ? 0 : .6) - Math.abs(len - (min + max) / 2) / max * .6;
    all.push({ i, j, v, s: S[i].s, e: S[j].e });
  }
  if (!all.length) {                         // nothing has the right length: take the best stretch there is
    const s = S[0].s, e = Math.min(S[S.length - 1].e, s + max); if (e - s < 3) return []; all.push({ i: 0, j: Math.max(0, S.findLastIndex(x => x.e <= e + .01)), v: 2, s, e });
  }
  all.sort((a, b) => b.v - a.v); const got = [];
  for (const c of all) { if (got.length >= count) break; if (got.some(g => Math.min(g.e, c.e) - Math.max(g.s, c.s) > .5)) continue; got.push(c); }
  return got.map(c => {
    const part = S.slice(c.i, c.j + 1), short = part.filter(x => { const n = x.to - x.from + 1; return n >= 3 && n <= 9; });
    const line = (short.length ? short : part).slice().sort((a, b) => b.heat - a.heat)[0], hook = line.text.split(" ").slice(0, 8).join(" ").replace(/^["“]|[.,;:"”]+$/g, "");
    return { start: Math.max(from, c.s - .15, S[c.i].from ? Math.min(c.s, words[S[c.i].from - 1].e) : 0), end: Math.min(to, c.e + .35, words[S[c.j].to + 1] ? Math.max(c.e, words[S[c.j].to + 1].s) : Infinity), score: Math.round(clamp(100 / (1 + Math.exp(-(c.v - 4.4) * .7)), 5, 99)), hook: hook.charAt(0).toUpperCase() + hook.slice(1) };
  }).sort((a, b) => b.score - a.score);
}
