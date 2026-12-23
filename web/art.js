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

const pile = (x, y, count) => Array.from({ length: count }, (_, i) => `
  <rect x="${x}" y="${y - i * 11}" width="38" height="12" rx="6"
    fill="url(#coin)" stroke="#d68a12"/><path d="M${x + 8} ${y + 6 - i * 11}h22"
    stroke="#fff0b8" stroke-width="2" stroke-linecap="round"/>`).join("");
export const coins = draw("100 100", COIN, `${pile(50, 77, 6)}${pile(10, 77, 3)}
  ${coin(29, 40, 11)}`);

export const piggy = draw("120 100", COIN + gradient("p1", "#ffb4bd", "#ef7f90"), `
  ${coin(62, 16, 12)}
  <path d="M34 76h14v16H37zM76 76h14l-3 16H76z" fill="#e06d80"/>
  <ellipse cx="62" cy="57" rx="41" ry="30" fill="url(#p1)"/>
  <path d="M30 34l-3-15 17 8z" fill="#ef7f90"/>
  <ellipse cx="21" cy="60" rx="11" ry="12" fill="#f58fa0"/>
  <circle cx="17" cy="60" r="2.4" fill="#b84b60"/>
  <circle cx="24" cy="60" r="2.4" fill="#b84b60"/>
  <circle cx="38" cy="49" r="3.4" fill="#4a2632"/>
  <path d="M52 31h20" stroke="#c95a6e" stroke-width="4" stroke-linecap="round"/>
  <path d="M102 52q12-3 8 7t3 6" stroke="#ef7f90" stroke-width="4" fill="none"
    stroke-linecap="round"/>`);

// Chú mèo đang ghi chép chi tiêu.
export const cat = draw("260 230", COIN + gradient("c1", "#ffc27a", "#ee9440")
  + gradient("c2", "#8f70ee", "#5b3cc4") + gradient("c3", "#d99a5c", "#b87338")
  + gradient("c4", "#b9c0cc", "#838c9c"), `
  <rect x="24" y="18" width="64" height="50" rx="9" fill="#d9a05f"/>
  <rect x="31" y="25" width="50" height="36" rx="4" fill="#bfe3f5"/>
  <circle cx="69" cy="35" r="5" fill="#ffd766"/>
  <path d="M31 61V52l14-11 13 11 9-6 14 10v5z" fill="#63b57d"/>
  <path d="M76 191q-6-62 54-62t56 62z" fill="url(#c2)"/>
  <path d="M84 52l6-32 27 20zM176 52l-6-32-27 20z" fill="url(#c1)"/>
  <path d="M92 44l3-14 13 11zM168 44l-3-14-13 11z" fill="#ffd9c2"/>
  <path d="M130 34c38 0 56 21 56 48s-20 47-56 47-56-20-56-47 18-48 56-48z"
    fill="url(#c1)"/>
  <path d="M130 36v17M116 38l3 13M144 38l-3 13" stroke="#cf7629"
    stroke-width="5" stroke-linecap="round"/>
  <ellipse cx="130" cy="101" rx="27" ry="19" fill="#fff3e2"/>
  <ellipse cx="107" cy="80" rx="7" ry="9" fill="#35231c"/>
  <ellipse cx="153" cy="80" rx="7" ry="9" fill="#35231c"/>
  <circle cx="109.500" cy="76.500" r="2.600" fill="#fff"/>
  <circle cx="155.500" cy="76.500" r="2.600" fill="#fff"/>
  <ellipse cx="92" cy="97" rx="8" ry="5" fill="#ff9d86" opacity=".7"/>
  <ellipse cx="168" cy="97" rx="8" ry="5" fill="#ff9d86" opacity=".7"/>
  <path d="M125 92h10l-5 6z" fill="#d9606a"/>
  <path d="M130 98q-1 8-9 7M130 98q1 8 9 7" stroke="#7b4634"
    stroke-width="2.600" fill="none" stroke-linecap="round"/>
  <rect x="6" y="190" width="248" height="22" rx="8" fill="url(#c3)"/>
  <path d="M94 143h72q6 0 7 6l5 41H82l5-41q1-6 7-6z" fill="url(#c4)"/>
  <circle cx="130" cy="167" r="7" fill="#eef1f6"/>
  <ellipse cx="83" cy="186" rx="13" ry="8" fill="#f7a959"/>
  <ellipse cx="177" cy="186" rx="13" ry="8" fill="#f7a959"/>
  <rect x="24" y="162" width="30" height="28" rx="6" fill="url(#c2)"/>
  <path d="M24 169h-4a7 7 0 0 0 0 14h4" fill="none" stroke="#6d4fd6"
    stroke-width="4"/>
  <path d="M33 183v-5M39 183v-10M45 183v-14" stroke="#ffd766" stroke-width="3.500"
    stroke-linecap="round"/>
  <path d="M218 168c-17-6-19-22-15-30 11 4 16 13 16 24 0-16 6-25 17-29 4 13-2
    29-17 35z" fill="#4fa56c"/>
  <path d="M203 166h32l-4 24h-24z" fill="#ee7f63"/>
  <rect x="200" y="162" width="38" height="8" rx="4" fill="#f59a80"/>`);
