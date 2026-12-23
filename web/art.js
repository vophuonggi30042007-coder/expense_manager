// Hình minh họa tự vẽ bằng SVG, không dùng ảnh có sẵn.
const gradient = (id, light, dark) => `<linearGradient id="${id}" x1="0" y1="0"
  x2="1" y2="1"><stop stop-color="${light}"/><stop offset="1"
  stop-color="${dark}"/></linearGradient>`;

const draw = (box, defs, body) => `<svg viewBox="0 0 ${box}"
  aria-hidden="true"><defs>${defs}</defs>${body}</svg>`;

const coin = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r}"
  fill="url(#coin)" stroke="#d68a12" stroke-width="1.5"/><circle cx="${x}"
  cy="${y}" r="${r * 0.62}" fill="none" stroke="#fff0b8" stroke-width="2"/>`;
const COIN = gradient("coin", "#ffd766", "#f0a11c");

export const wallet = draw("100 100", COIN + gradient("w1", "#9a7bf2", "#5b3cc4")
  + gradient("w2", "#8464e6", "#4a2eac"), `
  ${coin(60, 28, 15)}
  <path d="M14 34q0-8 9-9l50-7q8-1 8 7v12H14z" fill="url(#w2)"/>
  <rect x="12" y="33" width="76" height="52" rx="12" fill="url(#w1)"/>
  <path d="M20 41h58" stroke="#fff" stroke-opacity=".35" stroke-width="2.5"
    stroke-linecap="round" stroke-dasharray="5 5"/>
  <path d="M94 48v22H70a11 11 0 0 1 0-22z" fill="url(#w2)"/>
  <circle cx="71" cy="59" r="4.5" fill="#ffd766"/>`);

export const sack = draw("100 100", COIN + gradient("s1", "#63c98a", "#23824c"), `
  <path d="M39 15q5 5 11 0 6 5 12 0 6 3 2 9l-6 10H43l-6-10q-4-6 2-9z"
    fill="url(#s1)"/>
  <path d="M42 36h17c21 13 31 27 29 40-1 11-10 14-37 14S15 87 14 76c-1-13 8-27
    28-40z" fill="url(#s1)"/>
  <rect x="38" y="31" width="25" height="7" rx="3.5" fill="#ffd05c"/>
  <path d="M24 66c1-9 6-15 12-20" stroke="#fff" stroke-opacity=".4"
    stroke-width="4" stroke-linecap="round" fill="none"/>
  ${coin(52, 65, 15)}`);

export const bag = draw("100 100", gradient("b1", "#ff938b", "#dd4a50")
  + gradient("b2", "#ffb3ab", "#ee6a63"), `
  <path d="M35 44V29a15 15 0 0 1 30 0v15" fill="none" stroke="#c43d45"
    stroke-width="6" stroke-linecap="round"/>
  <path d="M25 35h50q6 0 7 6l6 42q1 8-7 8H19q-8 0-7-8l6-42q1-6 7-6z"
    fill="url(#b1)"/>
  <path d="M25 35h12L30 91H19q-8 0-7-8l6-42q1-6 7-6z" fill="url(#b2)"
    opacity=".7"/>
  <circle cx="35" cy="46" r="3" fill="#a92f39"/>
  <circle cx="65" cy="46" r="3" fill="#a92f39"/>`);
