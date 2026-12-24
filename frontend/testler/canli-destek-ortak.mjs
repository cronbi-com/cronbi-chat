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
export const ekipYaz = (konu, html) => raven('raven.api.raven_message.send_message', { channel_id: konu, text: html });
