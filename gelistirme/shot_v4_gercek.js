// v4: GERÇEK veri + gerçek model ile çalışan demo (port 7861) — mevzuat anlamsal arama ve AYM sekmesi
const { chromium } = require('playwright');
const OUT = process.argv[2] || '.';
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({viewport:{width:1280,height:1000}});
  const hatalar = []; p.on('pageerror', e => hatalar.push(String(e)));
  await p.goto('http://127.0.0.1:7861'); await p.waitForTimeout(2500);
  const tab = async (n) => { await p.getByRole('tab', {name: n}).click(); await p.waitForTimeout(700); };
  const bekle = async (m) => { await p.locator(`:text("${m}"):visible`).first().waitFor({timeout:60000}); };
  await tab('📖 Mevzuat'); await p.getByLabel('Madde ya da konu').fill('haksız fiil sorumluluğu');
  await p.getByRole('button', {name:'Mevzuat ara'}).click(); await bekle('anlam benzerliğine');
  await p.getByLabel('Maddeyi aç (sıra no)').fill('2'); await p.getByRole('button', {name:'Maddeyi göster'}).click(); await bekle('Bölüm:');
  await p.screenshot({path:`${OUT}/v4_1_mevzuat_anlamsal.png`, fullPage:true});
  await tab('🏛️ AYM bireysel başvuru'); await p.getByRole('button', {name:'AYM kararlarında ara'}).click(); await bekle('Esasa girilen');
  await p.getByRole('button', {name:'AYM kararını göster'}).click(); await bekle('Başvurunun konusu');
  await p.screenshot({path:`${OUT}/v4_2_aym_gercek.png`, fullPage:true});
  await tab('📄 Sözleşme ön tarama'); await p.getByRole('button', {name:'Tara'}).click(); await bekle('İlgili olabilecek hüküm');
  await p.screenshot({path:`${OUT}/v4_3_sozlesme_gercek.png`, fullPage:true});
  await b.close();
  if (hatalar.length) { console.log('SAYFA HATALARI:', hatalar); process.exit(1); }
  console.log('GERÇEK VERİ ARAYÜZ TESTİ GEÇTİ');
})().catch(e => { console.error(e); process.exit(1); });
