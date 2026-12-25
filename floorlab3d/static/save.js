// Pictures of the view as it stands: PNG, JPG, or a one-page PDF.

function download(blob, name) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

const blobOf = (canvas, type) => new Promise((done) => canvas.toBlob(done, type, 0.92));

// an A4 landscape page holding the JPEG, fitted and centred
async function pdfOf(canvas) {
  const jpeg = new Uint8Array(await (await blobOf(canvas, 'image/jpeg')).arrayBuffer());
  const scale = Math.min(814 / canvas.width, 567 / canvas.height);
  const [w, h] = [canvas.width * scale, canvas.height * scale];
  const draw = `q ${w.toFixed(2)} 0 0 ${h.toFixed(2)} ${((842 - w) / 2).toFixed(2)} ${((595 - h) / 2).toFixed(2)} cm /I Do Q`;
  const text = new TextEncoder();
  const parts = [], offsets = [];
  let length = 0;
  const add = (part) => { const bytes = typeof part === 'string' ? text.encode(part) : part; parts.push(bytes); length += bytes.length; };
  const object = (...body) => { offsets.push(length); add(`${offsets.length} 0 obj\n`); body.forEach(add); add('\nendobj\n'); };
  add('%PDF-1.4\n');
  object('<< /Type /Catalog /Pages 2 0 R >>');
  object('<< /Type /Pages /Kids [3 0 R] /Count 1 >>');
  object('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Resources << /XObject << /I 4 0 R >> >> /Contents 5 0 R >>');
  object(`<< /Type /XObject /Subtype /Image /Width ${canvas.width} /Height ${canvas.height} /ColorSpace /DeviceRGB `
    + `/BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`, jpeg, '\nendstream');
  object(`<< /Length ${draw.length} >>\nstream\n${draw}\nendstream`);
  const table = length;
  add(`xref\n0 ${offsets.length + 1}\n0000000000 65535 f \n`);
  for (const at of offsets) add(`${String(at).padStart(10, '0')} 00000 n \n`);
  add(`trailer\n<< /Size ${offsets.length + 1} /Root 1 0 R >>\nstartxref\n${table}\n%%EOF`);
  return new Blob(parts, { type: 'application/pdf' });
}

export async function savePicture(canvas, format) {
  const blob = format === 'pdf' ? await pdfOf(canvas) : await blobOf(canvas, format === 'jpg' ? 'image/jpeg' : 'image/png');
  download(blob, `floorplan.${format}`);
}
