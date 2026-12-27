// Đọc ảnh hóa đơn ngay trong trình duyệt, ảnh không gửi đi đâu.
// zxing-wasm đọc mã QR, tesseract.js nhận dạng chữ bằng mạng nơ-ron.
const SOURCES = window.LIBRARY_URL ? [window.LIBRARY_URL]
  : ["https://cdn.jsdelivr.net/npm/", "https://unpkg.com/"];
const BARCODE = "zxing-wasm@3.1.9/dist/";
const OCR = "tesseract.js@7.0.0/dist/";
const CORE = "tesseract.js-core@7.0.0";
const WORDS = "@tesseract.js-data/chi_tra@1.0.0/4.0.0_best_int";
const LONG_SIDE = 2000;
const SKEW_SIDE = 600;
const MAX_ANGLE = 12;

async function firstSource(load) {
  let failure;
  for (const base of SOURCES) {
    try { return await load(base); } catch (error) { failure = error; }
  }
  throw failure;
}

function blank(width, height) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  return [canvas, canvas.getContext("2d", { willReadFrequently: true })];
}

// Ảnh chụp bằng điện thoại rất lớn, thu nhỏ để đọc nhanh hơn.
async function open(file) {
  const picture = await createImageBitmap(file,
    { imageOrientation: "from-image" });
  const scale = Math.min(1,
    LONG_SIDE / Math.max(picture.width, picture.height));
  const [canvas, pen] = blank(Math.round(picture.width * scale),
    Math.round(picture.height * scale));
  pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
  return canvas;
}

// Chia cho độ sáng xung quanh để bóng đổ không che mất chữ.
function clean(source) {
  const { width, height } = source;
  const [canvas, pen] = blank(width, height);
  pen.drawImage(source, 0, 0);
  const [small, smallPen] = blank(Math.ceil(width / 40),
    Math.ceil(height / 40));
  smallPen.imageSmoothingQuality = "high";
  smallPen.drawImage(source, 0, 0, small.width, small.height);
  const [light, lightPen] = blank(width, height);
  lightPen.imageSmoothingQuality = "high";
  lightPen.drawImage(small, 0, 0, width, height);
  const image = pen.getImageData(0, 0, width, height);
  const around = lightPen.getImageData(0, 0, width, height).data;
  const { data } = image;
  const gray = (pixels, i) =>
    pixels[i] * 0.3 + pixels[i + 1] * 0.59 + pixels[i + 2] * 0.11;
  for (let i = 0; i < data.length; i += 4) {
    const value = gray(data, i) / Math.max(1, gray(around, i)) * 235;
    data[i] = data[i + 1] = data[i + 2] = (value - 128) * 1.6 + 128;
  }
  pen.putImageData(image, 0, 0);
  return canvas;
}

// Thử nhiều góc, góc đúng làm các dòng chữ dồn vào ít hàng nhất.
function tilt(source) {
  const scale = SKEW_SIDE / Math.max(source.width, source.height);
  const width = Math.round(source.width * scale);
  const height = Math.round(source.height * scale);
  const [, pen] = blank(width, height);
  pen.drawImage(source, 0, 0, width, height);
  const { data } = pen.getImageData(0, 0, width, height);
  const edges = [];
  for (let y = 1; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const here = (y * width + x) * 4;
      if (Math.abs(data[here] - data[here - width * 4]) > 40) {
        edges.push(x, y);
      }
    }
  }
  let best = 0;
  let angle = 0;
  for (let step = -MAX_ANGLE; step <= MAX_ANGLE; step += 0.25) {
    const slope = Math.tan(step * Math.PI / 180);
    const rows = new Float64Array(height + 2 * width);
    for (let i = 0; i < edges.length; i += 2) {
      rows[Math.round(edges[i + 1] - edges[i] * slope) + width] += 1;
    }
    const score = rows.reduce((sum, count) => sum + count * count, 0);
    if (score > best) { best = score; angle = step; }
  }
  return angle * Math.PI / 180;
}

function straighten(source) {
  const [canvas, pen] = blank(source.width, source.height);
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.translate(canvas.width / 2, canvas.height / 2);
  pen.rotate(-tilt(source));
  pen.drawImage(source, -canvas.width / 2, -canvas.height / 2);
  return canvas;
}

let barcodes;
async function readCodes(canvas) {
  barcodes ??= firstSource(async (base) => {
    const library = await import(`${base}${BARCODE}es/reader/index.js`);
    await library.prepareZXingModule({
      overrides: {
        locateFile: () => `${base}${BARCODE}reader/zxing_reader.wasm`,
      },
      fireImmediately: true,
    });
    return library;
  }).catch((error) => { barcodes = null; throw error; });
  const pixels = canvas.getContext("2d")
    .getImageData(0, 0, canvas.width, canvas.height);
  const found = await (await barcodes).readBarcodes(pixels,
    { formats: ["QRCode"], tryHarder: true, maxNumberOfSymbols: 4 });
  return found.map(({ bytes }) => Array.from(bytes,
    (byte) => byte.toString(16).padStart(2, "0")).join(""));
}

let recognizer;
async function readWords(canvas) {
  recognizer ??= firstSource(async (base) => {
    const { default: library } =
      await import(`${base}${OCR}tesseract.esm.min.js`);
    return library.createWorker("chi_tra", 1, {
      workerPath: `${base}${OCR}worker.min.js`, corePath: `${base}${CORE}`,
      langPath: `${base}${WORDS}`,
    });
  }).catch((error) => { recognizer = null; throw error; });
  const { data } = await (await recognizer)
    .recognize(straighten(clean(canvas)));
  return data.text;
}

// understand(codes, text) trả kết quả; có số tiền trong mã QR thì thôi đọc chữ.
export async function readReceipt(file, understand) {
  const canvas = await open(file);
  const codes = await readCodes(canvas).catch(() => []);
  const invoice = codes.length ? understand(codes, "") : null;
  if (invoice?.source === "invoice") return invoice;
  return understand([], await readWords(canvas));
}
