// v5 taslak site: girdiler boş gelir; test her sekmede kutuları doldurur, düğmelere basar, ekran görüntüsü alır (port 7861).
const { chromium } = require('playwright');
const OUT = process.argv[2] || '.';
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({viewport:{width:1280,height:900}});
  const hatalar = []; p.on('pageerror', e => hatalar.push(String(e)));
  await p.goto('http://127.0.0.1:7861'); await p.waitForTimeout(3000);
  const tab = async (n) => { await p.getByRole('tab', {name: n, exact: true}).click(); await p.waitForTimeout(700); };
  const bekle = async (m) => { await p.locator(`:text("${m}"):visible`).first().waitFor({timeout:60000}); };
  const yaz = async (etiket, metin) => { await p.getByLabel(etiket, {exact: true}).locator('visible=true').first().fill(metin); };
  const bas = async (ad) => { await p.getByRole('button', {name: ad, exact: true}).locator('visible=true').first().click(); };
  await p.screenshot({path:`${OUT}/v5_0_acilis.png`});
  if (await p.locator(':text("Built with Gradio"):visible').count()) hatalar.push('Gradio alt bilgisi görünüyor');
  if (await p.locator(':text("Examples"):visible').count()) hatalar.push('Örnek düğmeleri görünüyor');
  await tab('Emsal kararlar'); await yaz('Olay', 'İşçi altı yıl çalıştıktan sonra savunması alınmadan işten çıkarıldı; kıdem ve ihbar tazminatı istiyor.');
  await bas('Ara'); await bekle('Yöntem notu'); await bas('Kararı aç'); await bekle('Çıkarılan sonuç');
  await p.screenshot({path:`${OUT}/v5_1_emsal.png`, fullPage:true});
  await tab('AYM başvuruları'); await yaz('Olay ve iddia edilen hak ihlali', 'Açtığım alacak davası dokuz yıl sürdü, duruşmalar sürekli ertelendi.');
  await bas('Ara'); await bekle('Esasa girilen'); await bas('Kararı aç'); await bekle('Başvurunun konusu');
  await p.screenshot({path:`${OUT}/v5_2_aym.png`, fullPage:true});
  await tab('Mevzuat'); await yaz('Madde ya da konu', 'haksız fiil sorumluluğu'); await bas('Ara'); await bekle('madde bulundu');
  await yaz('Sıra no', '2'); await bas('Maddeyi aç'); await bekle('Kaynak');
  await p.screenshot({path:`${OUT}/v5_3_mevzuat.png`, fullPage:true});
  await tab('Sözleşme tarama'); await yaz('ya da metin', 'HİZMET SÖZLEŞMESİ\n\nMadde 1- Konu\nİşbu sözleşme bakım hizmetini düzenler.\n\nMadde 2- Fesih\nHizmet Alan herhangi bir gerekçe göstermeksizin sözleşmeyi tek taraflı olarak feshedebilir.\n\nMadde 3- Cezai Şart\nGecikilen her gün için aylık bedelin %5i oranında cezai şart ödenir.\n\nMadde 4- Sorumluluk\nHizmet Alan hiçbir zarardan sorumlu tutulamaz.');
  await bas('Tara'); await bekle('İlgili olabilecek hüküm');
  await p.screenshot({path:`${OUT}/v5_4_sozlesme.png`, fullPage:true});
  await tab('Genel arama'); await yaz('Sorunuz', 'TBK 344'); await bas('Ara'); await bekle('Belirlenmesi');
  await p.screenshot({path:`${OUT}/v5_5_genel.png`, fullPage:true});
  await b.close();
  if (hatalar.length) { console.log('SORUNLAR:', hatalar); process.exit(1); }
  console.log('v5 ARAYÜZ TESTİ GEÇTİ');
})().catch(e => { console.error(e); process.exit(1); });
