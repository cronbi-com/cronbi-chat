// Canlı destek denetimlerinin ortak parçası: ekip üyesi Raven'i gerçek HTTP ile kullanır.
//   SOHBET_ADRESI  Yerel sohbet sitesi. Örneğin http://chat.localhost:8581
//   DESTEK_AJANI   Bir ekip üyesinin API anahtarı, "anahtar:gizli" biçiminde.
//   DESTEK_KANALI  "deneme" sitesinin Raven kanalı. Ekip üyesi bu kanalda olmalıdır.
export const SOHBET = process.env.SOHBET_ADRESI || 'http://chat.localhost:8581';
export const AJAN = process.env.DESTEK_AJANI;
export const KANAL = process.env.DESTEK_KANALI;
if (!AJAN || !KANAL) {
  console.error('DESTEK_AJANI ve DESTEK_KANALI değişkenlerini yazın.');
  process.exit(2);
}

export async function raven(yontem, govde) {
  const y = await fetch(`${SOHBET}/api/method/${yontem}`, {
    method: 'POST', headers: { Authorization: `token ${AJAN}`, 'Content-Type': 'application/json' }, body: JSON.stringify(govde),
  });
  if (!y.ok) throw new Error(`${yontem} ${y.status} ${(await y.text()).slice(0, 200)}`);
  return (await y.json()).message;
}

/** Ekibin ekranında görünen yazılar, eskiden yeniye. */
export async function oku(kanal) {
  const { messages } = await raven('raven.api.chat_stream.get_messages', { channel_id: kanal, limit: 200 });
  return messages.filter((m) => m.message_type === 'Text').sort((a, b) => (a.creation < b.creation ? -1 : 1));
}

/** İlk mesajında bu metin geçen görüşmelerin konuları. */
export const konular = async (metin) => (await oku(KANAL)).filter((m) => m.is_thread && m.text.includes(metin)).map((m) => m.name);
/** Raven'in kendi ekranı gibi gönderir: önce dosyalar yüklenir, sonra yazıyla birlikte tek istekte gider. */
export async function ekipGonder(konu, dosyalar, html = '') {
  const files = [];
  for (const [ad, icerik] of dosyalar) {
    const form = new FormData();
    form.set('file', new Blob([icerik]), ad);
    form.set('is_private', '1');
    const y = await fetch(`${SOHBET}/api/method/upload_file`, { method: 'POST', headers: { Authorization: `token ${AJAN}` }, body: form });
    if (!y.ok) throw new Error(`upload_file ${y.status} ${(await y.text()).slice(0, 200)}`);
    const { file_url, file_size } = (await y.json()).message;
    files.push({ file_url, file_size });
  }
  return raven('raven.api.raven_message.send_message_with_attachments', { channel_id: konu, content: html, files, client_id: crypto.randomUUID() });
}
/** Geçerli ve küçük bir PDF. Genişlik değişince içerik de değişir. */
export function pdf(genislik = 50) {
  const parca = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Count 1/Kids[3 0 R]>>', `<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${genislik} 50]>>`];
  let metin = '%PDF-1.4\n';
  const yerler = parca.map((p, i) => { const yer = metin.length; metin += `${i + 1} 0 obj${p}endobj\n`; return yer; });
  const tablo = metin.length;
  metin += `xref\n0 4\n0000000000 65535 f \n${yerler.map((y) => `${String(y).padStart(10, '0')} 00000 n \n`).join('')}trailer<</Size 4/Root 1 0 R>>\nstartxref\n${tablo}\n%%EOF\n`;
  return Buffer.from(metin);
}
export const ekipYaz = (konu, html) => raven('raven.api.raven_message.send_message', { channel_id: konu, text: html });
