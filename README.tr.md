<p align="center"><img src="docs/assets/banner.tr.svg" alt="Hardware for Anything" width="100%"></p>

# Hardware for Anything · AI'dan Bağımsız Donanım Tasarım Şablonu

[English](README.md) · **Türkçe**

**Model ve platformdan bağımsız, tekrarlanabilir donanım tasarım projesi; maliyet/performans dengesi proje hedefine göre seçilir.**

<p align="center"><img src="docs/assets/demo.tr.gif" alt="Anlatımından blok diyagrama, okunaklı şematiğe, tek sıralı PDF'e ve her adımda senin onayına" width="820"></p>

[![tests](https://github.com/d0ukan/hardware-for-anything/actions/workflows/tests.yml/badge.svg)](https://github.com/d0ukan/hardware-for-anything/actions/workflows/tests.yml) · Lisans: [MIT](LICENSE) · Sürüm: v2.09 ([değişiklikler](CHANGELOG.md))

[![Template](https://img.shields.io/badge/GitHub-şablon-2ea44f?logo=github)](https://github.com/d0ukan/hardware-for-anything/generate) ![EDA](https://img.shields.io/badge/EDA-KiCad%20%C2%B7%20Altium%20%C2%B7%20EasyEDA-2b7bbf) ![AI](https://img.shields.io/badge/AI-her%20asistan-6b5bd6) ![Python](https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&logoColor=white) ![OS](https://img.shields.io/badge/OS-Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-555)

Bu şablon tek bir yönetici ajan ve iki uzman rol ile şematikten PCB'ye kadar tasarım, bağımsız review, ortak donanım kütüphanesi ve kontrollü üretim çıktısı hazırlamak için kullanılır. Kural ve rol dosyaları İngilizcedir; AI asistanlar sizin dilinizde cevap verir.

| Rol | Taşınabilir rol tanımı | Görev |
| :--- | :--- | :--- |
| Hardware Manager | `agents/Manager.md` | Gereksinimler, kararlar, görevler ve onaylar |
| Hardware Designer | `agents/Designer.md` | Şematik, footprint, 3D model, PCB ve düzeltmeler |
| Hardware Reviewer | `agents/Reviewer.md` | Bağımsız tasarım ve üretim dosyası doğrulaması |

<p align="center"><img src="docs/assets/pipeline.tr.svg" alt="Başlangıç, şematik, PCB, çıktılar ve teslim; G0, G0.5 ve G1 onayları" width="100%"></p>

## Bir bakışta

| | | | |
| :---: | :--- | :---: | :--- |
| 🤖 | **Her AI, her EDA, her işletim sistemi:** Claude, Codex, Gemini …; KiCad, Altium, EasyEDA; Windows, macOS, Linux | 🚦 | **Her kapıyı sen onaylarsın:** gereksinim G0, PCB girdileri G0.5, export G1 |
| 🔍 | **Bağımsız review:** Hafif, Orta veya Yüksek (iki Reviewer) | 📐 | **Okunur şematik:** tel, güç sembolü, standart sayfa |
| 🔌 | **MCP kurulumu önerilir:** bu proje ya da tüm projeler, sadece senin onayınla | 🌍 | **Yerel tedarik:** ülken, kullanıcının aldığı modüller, drop-in muadiller |
| 📡 | **Diferansiyel ve RF:** şematikte belli, PCB'de çift olarak çizilir | 📦 | **Teslim kontrolleri:** BOM/PnP, manifest hash, git'li veya git'siz değişiklik bağlama |

### Ekip nasıl çalışır

```mermaid
flowchart LR
    U(["👤 Sen"]) <-->|"sorular · onaylar"| M["🧭 Manager"]
    M -->|"görev"| D["🛠️ Designer"]
    D -->|"şematik · PCB · çıktılar"| R["🔍 Reviewer"]
    R -->|"PASS / REWORK"| M
    M -.->|"Yüksek yoğunluk"| R2["🔍 Reviewer 2"]
    M --- S[("workflow-state.json")]
    classDef you fill:#efe9ff,stroke:#6b5bd6,color:#1f2328
    classDef mgr fill:#fff4d6,stroke:#d9a441,color:#1f2328
    classDef des fill:#e7f5ee,stroke:#2f9e6b,color:#1f2328
    classDef rev fill:#e6f0fa,stroke:#2b7bbf,color:#1f2328
    class U you
    class M mgr
    class D des
    class R,R2 rev
```

## AI sohbetinde repo linkiyle başlamak

En kısa yol: herhangi bir AI asistanına repo linkini verip şunu yaz:

> Bu repoyu incele (önce AGENTS.md ve llms.txt). Bu repoyu kullanarak bir kart tasarlamak istiyorum.

AI şunları yapar ([AGENTS.md](AGENTS.md), "AI started from a repo link" bölümü):
- Tüm kuralları baştan okumaz; dizini ve aşamaya göre okuma setini kullanır. Bu token ve kredi tasarrufu sağlar.
- Senden GitHub'da **Use this template** ile kendi kopyanı oluşturmanı ister.
- Dosya erişimi yoksa (web sohbeti) kararları sohbette tutar, dosyalara yapıştıracağın içerikleri ve çalıştıracağın komutları verir; çalışmamış kontrolü geçmiş göstermez. `projectctl.py next` çıktısını yapıştırırsan oradan devam eder.
- İlk soruları kısa adımlarla, aşağıdaki "İlk sorular" sırasıyla sorar.
- Şebeke/yüksek gerilim, çok hücreli lityum, hastaya bağlı medikal veya Havacılık DAL A/B gibi durumlarda insan mühendis onayını zorunlu tutar (AI-09).

Dosya ve EDA erişimi olan bir araçta (Claude Code, Codex, Gemini CLI vb.) kendi kopyanı açıp aşağıdaki hızlı başlangıçla devam et.

## Hızlı başlangıç

1. Bu repoyu GitHub'da **Use this template** ile kopyala (veya ZIP'i aç). Repo sahibi bu düğmeyi **Settings → General → Template repository** ile açar.
2. Proje klasörünü kullandığın AI geliştirme aracında aç. Dosya ve EDA erişimini, yetkileri ve ajan desteğini kontrol et.
3. Kullandığın AI'a şu talimatı ver:

   > AGENTS.md ve agents/Manager.md talimatlarını uygula. Project-README.md ve project/workflow-state.json dosyalarındaki mevcut durumu kontrol et. Yeni projeyse Project Intake sorularını sor; mevcut projeyse kaldığımız yerden devam et. Onayım gelmeden ilgili tasarım aşamasına başlama.

4. Manager kararları `Project-README.md` dosyasına, onay/review durumunu `project/workflow-state.json` dosyasına kaydeder. G0 öncesinde gereksinimleri, layout öncesinde G0.5 ile PCB girdilerini onaylatır.
5. Aktif görev gerektiğinde Designer veya Reviewer'a verilir. Sıradaki adım ve komutu: `python scripts/projectctl.py next`.

## İlk sorular

```mermaid
flowchart TB
    subgraph r1[" "]
        direction LR
        a["💬 Anlatım tarzı<br/>hızlı · dengeli · detaylı"] --> b["💡 Proje fikri"] --> c["🏷️ Ad · kod · rev"] --> d["🖥️ EDA + MCP"]
    end
    subgraph r2[" "]
        direction LR
        e["🎯 Amaç · boyut"] --> f["⭐ Profil · hedef"] --> g["🔧 Teknik · tedarik"] --> h["🔍 Review yoğunluğu"] --> G0{{"✅ G0"}}
    end
    r1 --> r2
    classDef gate fill:#fff4d6,stroke:#d9a441,color:#1f2328
    class G0 gate
    style r1 fill:none,stroke:none
    style r2 fill:none,stroke:none
```

## Proje kimliği ve çıktı isimleri

<p align="center"><img src="docs/assets/outputs.tr.svg" alt="Her revizyon için üretim paketi: Gerber, BOM, tedarikçi BOM, PnP, şematik, montaj çizimi, üretim notu, 3D; hepsinde aynı antet" width="100%"></p>

Manager anlatım tercihi ve proje fikrinden (INT-55) sonra proje adı, proje kodu, revizyon ve varsa varyantı sorar (INT-49). Kod biçimini kullanıcı belirler. Tüm çıktılar bu kimlikle adlandırılır:

| Durum | Önek | Örnek dosyalar |
| :--- | :--- | :--- |
| Revizyon | `DR00627-R01` | `DR00627-R01_BOM.csv`, `_PnP.csv`, `_SCH.pdf`, `_ASSY.pdf`, `_Gerber.zip` |
| Varyant A | `DR00627-AV-R01` | `DR00627-AV-R01_BOM.csv`, `DR00627-AV-R01_PnP.csv` |

<details><summary><b>Tüm ayrıntılar (46 madde)</b></summary>

- Bakır, outline veya stack-up değişirse yeni **revizyon**; sadece takılan parçalar değişirse **varyant** (REL-01).
- Revizyon atlatılırken kullanıcıya "ne değişti, neden?" sorulur ve `REVISION-HISTORY.md` dosyasına yazılır (REL-02).
- AI "Ne yapmak istiyorsun? Yoksa ben proje fikri önereyim mi?" diye sorar; fikir istersen önceki projelerine ve ilgi alanlarına göre 3–5 fikir sunar (INT-55). Senin seçmediğin bir projeye başlamaz.
- Başta **boyut sınırı** (konnektörler dahil en fazla en × boy × yükseklik, ya da "mümkün olduğunca küçük" / "sınır yok", INT-19) ve **katman sayısı** sorulur: senin hedefin, ya da AI uygun en düşük sayıyı (2, 4, 6 …) seçip nedenini söyler (INT-20).
- **Tasarımı sen de kontrol edebilirsin (isteğe bağlı):** şematik review'dan sonra AI "Şematik bitti, kontrol etmek ister misin?" diye sorar. Evet dersen şematiği PDF ve görsel olarak gösterir, EDA programında açıp bakmanı ister; hayır dersen devam eder. G1'den önce PCB için aynısı 3D görsellerle yapılır (SCH-08, LAY-32).
- **AI seni atlayamaz:** kapıların arasındaki dört durak (blok diyagram, şematik kontrolü, yerleşim, PCB kontrolü) senin kendi sözünle kayda geçer; kayıt yoksa araç sonraki incelemeyi ve kapıyı reddeder. `AGENTS.md`'nin başında kısa bir "dur ve sor" listesi var, tercihlerin tek tabloda tutulur ve her aşamada okunur, `projectctl.py audit` eksik veya eskimiş her şeyi listeler (AI-02).
- **Önce yerleşim, routing senin onayınla:** AI yerleşim ve routing'i tek seferde yapmaz. Yerleşim tercihini sorar, sadece parçaları yerleştirir; ayrı bir ajan routing kolay olsun diye yerleşime hızlıca bakar (çapraz bağlantılar, çıkış yeri, kritik yolun önündeki parçalar; REV-22), sonra üstten, alttan, yandan ve açılı 3D görselleri kısa bir özet ve kendi önerileriyle gösterir (ör. "güç yolu kısalsın diye J2'yi sol kenara al"). Bir parçanın 3D modeli eksikken yerleşim bitmiş sayılmaz. Routing ancak sen yerleşime okey dedikten sonra başlar (LAY-35).
- **Daha hızlı ve az token'lı routing (karma):** yerleşim onayıyla birlikte AI routing yöntemini de sorar. Autorouter varsa varsayılan: kritik netleri (güç, switching, kristal, RF, diferansiyel çift) AI elle çizer ve kilitler, kalanını Freerouting (ücretsiz, yerel) veya EDA programının kendi router'ı çizer; sonra cleanup, DRC ve routing kontrolü hepsini denetler. Sorunlar görselle gösterilir ve AI "ben mi düzelteyim, sen mi?" diye sorar; sadece kötü kısım yeniden çizilir. Bulut router'lar sadece sen istersen (LAY-14, REV-22).
- **Proje başında araç sürümleri kontrol edilir:** EDA programı, MCP sunucusu ve Freerouting son sürümle karşılaştırılır; güncelleme sadece senin onayınla (INT-54).
- **Önce göster, sonra sor:** her önemli adımda (ana parçalar, şematik, stack-up, yerleşim, kritik routing, polygonlar, çıktılar) AI görsel veya dosya gösterir, kısa özet ve önerilerini söyler, senin okeyinle devam eder. Ne kadar yakından takip edeceğini sen seçersin: her önemli adım, sadece ana kontroller (varsayılan) veya sadece onay kapıları (AI-02).
- **İnsanın okuyabileceği şematik** (SCH-09…12): blok içinde gerçek tel, beslemeler için güç sembolü, az net etiketi, üst üste binmeyen yazılar, soldan sağa akış. AI kendi çiziminin PNG'sine bakar, ERC çalıştırır ve net listesini verir; okunmuyorsa Reviewer REWORK verir (REV-15). Çok pinli parçalardan teller uzun ve düz çıkar, çevresi boş bırakılır; netler birbirine girmez (SCH-10).
- Her komponente mümkünse en az 1 drop-in muadil bulunur (DFM-14).
- **Komponentler tek yüzde mi, iki yüzde mi** PCB'den önce sorulur (PCB-22); varsayılan tek yüz (daha ucuz).
- **Yerleşim yoğunluğu** da sorulur (PCB-23): Yüksek (sıkı) · Orta (dengeli, varsayılan) · Düşük (ferah). Boyut sınırı veya kutu varsa yoğunluk otomatik ona göre olur ve sana söylenir.
- **Montaj sorulur** (PCB-26): vida, spacer, kutu yuvası, DIN ray, kart üstüne kart veya hiçbiri; vida ölçüsü, kaplamalı mı, delikleri AI mı koysun, sen mi verirsin, kutu mu belirler; çoklu PCB'de birleşme şekli, flex'te bükülme ve stiffener. STEP / DWG / DXF dosyan varsa kart ona göre yapılır (dış hat, delikler, kesikler, yükseklik) ve 3D'de kontrol edilir.
- **Düzenli test pad'leri** (LAY-06): işleve göre gruplu, eşit aralıklı sıra veya ızgara halinde, her biri net adıyla etiketli, her grupta bir GND noktası.
- **Temiz yol, silk ve polygon:** yol pad'den pad'e tek genişlikte kalır, via geçişinde de; DRC bunu zorlar (LAY-15, KiCad kural örneği `Hardware-Library/drc-rules/` içinde); designator'lar seçilen tek tarafta, aynı stil ve aynı açıda, görünür seçtiysen hepsi görünür; tüm silk yazılar aynı yönden okunur; LED ve butonlara gerçek işlevini yazan etiket, istersen ters kontrast (PCB-19/20); dead copper seçimine göre silinir veya via ile bağlanır, sebepsiz boşluk kalmaz (PCB-27, GND-08). Reviewer'lar bunların hepsini kontrol eder.
- **Kenar mesafesi ve via tenting sorulur** (PCB-24, PCB-25): varsayılan parça–kenar 3 mm; via'lar varsayılan kapalı (tented), güç via'ları daha büyük ve açık olabilir.
- **Temiz silkscreen ve tam 3D:** yazı pad'e binmez, parçanın altında kalmaz, yanlış parçanın yanında durmaz (DRC, `check-silk` komutu ve render ile kontrol edilir); her parçanın 3D modeli olur. Modeller kütüphaneden, üreticiden veya model sitelerinden (SnapMagic, Ultra Librarian, LCSC …) gelir ve datasheet ile karşılaştırılır. Eksik model sana bildirilir ve sorulur: STEP'i sen mi paylaşırsın, AI kurulu CAD programında mı çizer, yoksa (onayınla) FreeCAD + MCP kurup orada mı çizer (LAY-30, LAY-34).
- **Test noktaları başta sorulur** (INT-58): yok, elle ölçüm padi (varsayılan 1.5 × 1.5 mm SMD, küçük kartta 1.0 mm) veya pogo pinli fikstür (≥ 1.0 mm pad, 2.54 mm aralık, tek yüz, hizalama delikleri); ayrıca hangi hatlarda olacağı.
- **Tek ve sıralı şematik PDF'i** (SCH-08, SCH-15): şematik bitince her zaman tek PDF alırsın: kapak (logon, proje bilgileri, açılı 3D görüntü), içindekiler, blok diyagram, TOP LEVEL, devre sayfaları ve en sonda revizyon geçmişi. Her projede aynı şablonlar, tüm projeler aynı görünümde.
- **Her çıktıda senin kimliğin:** logo/ikon/sembol/imza, adın, proje kodu, revizyon, varyant ve tarih şematikte, PCB'de, BOM'da, PnP'de ve her PDF'te (REL-05); `Manufacturing/templates/` içinde kenarlıklı başlık bloklu hazır Excel şablonları (`bom.xlsx`, `bom-supplier.xlsx`, `pnp.xlsx`); AI bunları kopyalayıp doldurur, baştan yapmaz. XLSX yazamayan ortamda (ör. web sohbet) CSV verir, sen şablona yapıştırırsın. Ana dosya Excel, yanında CSV de verilir.
- **Fabrika çıktıları:** BOM CSV + Excel + PDF (Excel ve PDF'te senin antetin, logon ve imzan; Excel'de ayrıca fiyat, stok ve toplam); PnP CSV + `.txt` + Excel + PDF; dizgici/tedarikçiyle paylaşmak için Excel + CSV kısa BOM (sadece designator, üretici, MPN, adet ve varsa muadil); tüm BOM'lar tek düzende: parça başına bir satır ve gruplu designator'lar, standart açıklama (`CAP_CER_100nF_50V_X7R_10%_0402`), Manufacturer#1 / #2 kolonları, sol üstte logon, ikonun veya imzan olan başlık (bölüm 09); JLCPCB formatında BOM sadece LCSC/Asya tedarikinde, Aerospace'te asla (bölüm 09).
- **FMECA için Aerospace BOM:** yetkili distribütör, CoC/lot, nitelik (MIL/QML/AEC-Q, VID/SMD), FIT, MTBF ve kaynağı; entegrelerin errata belgeleri kontrol edilir (AVI-11, AVI-12).
- **Tam clearance tablosu** (bölüm 01): trace, bakır, via, annular ring, PTH/NPTH, delik–delik, delik–bakır, pad, mask, silkscreen ve kenar; ek ücret çıkmasın diye JLCPCB/PCBWay sınırlarının biraz üstünde.
- **Dokümanlarda senin adın ve logon:** AI Designer / Checked by için adını veya takma adını sorar ve logon/ikonun, imzan veya doküman numaranla birlikte şematiğin ve her PDF/çizimin antetine koyar; asla "AI" yazmaz (INT-49, SCH-14, REL-05).
- **Sadece projen yayınlanır:** projenin ilk commit'inden önce AI `project/project.gitignore` ekler, şablon dosyaları senin repona girmez (AI-12).
- **Hızlı, dengeli veya detaylı başlangıç** (INT-60): kartı zaten anlattıysan AI hızlı başlar: tek mesajda sadece eksik olanı sorar (ne yapar, besleme, boyut, EDA programı), sonra kendi seçimlerini tek tabloda blok diyagramla gösterir; okeyinle tasarım başlar. Dengelide kartta göreceğin seçimler de sorulur (konnektör, LED, katman, montaj, silkscreen …); detaylıda projeye uyan her şey sorulur. Güvenlik soruları hiç atlanmaz.
- **Dizgi ve kılıf en başta sorulur** (INT-18, INT-59): el havyası, stencil veya PCBA; ardından çoktan seçmeli olarak en küçük pasif boyutu (01005 … 1206, THT) ve izin verilen IC kılıfları (bacaklı, QFN, LGA, BGA, THT).
- **Bir bakışta anlaşılan blok diyagram** (INT-26): güç yolu, beslemeler, ana IC, haberleşme, sensörler, RF, elektromekanik parçalar ve konnektörler; her projede aynı düzen ve renkler. Çizimi script yapar, boşta kalan veya kesişen ok olmaz. Şematik başlamadan sen onaylarsın.
- **Gereken yerde simülasyon** (VER-08): AI riskli blokları (güç, filtre, kararlılık, RF) LTspice/ngspice ile, RF / yüksek hızlı projelerde openEMS ile simüle etmeyi önerir; eksik programı onayınla kurar; TINA-TI gibi araçlar için devreyi sana hazırlar ([MCP-SETUP.md](MCP-SETUP.md)).
- **Yazılım için pin haritası** (SCH-17): pin tablosu ve C header (`_pins.h`) ezberden değil, netlist'ten çıkar.
- **İlk test birlikte** (VER-09): kart gelince AI adım adım yönlendirir; neyi ölçeceğini ve kaç çıkması gerektiğini söyler.
- **Hatalardan ders alır** (VER-14): arızalar ve düzeltmeler `Hardware-Library/catalog/lessons.csv` dosyasına yazılır; sonraki projede önce ona bakılır.
- **Her onaydan önce kısa özet** (MGR-18): yapılan, kararlar, riskler, sırada ne var; şematikten önce blok diyagram ve ana parça listesi, PCB'den önce kart taslağı, çıktılardan önce maliyet ve stok.
- **Şematik değişikliği yeniden kontrol edilir:** incelemeden sonraki her değişikliğe ayrı bir ajan yeniden bakar: küçük değişiklikte bir, kritik blokta iki, yapısal değişiklikte üç ajan. Dokunulan bloğun hesabı ve simülasyonu yeniden koşar; eski sonuç geçersiz sayılır (REV-08, VER-08).
- **Routing kontrolü yoğunluğa göre:** Light'ta tek ayrı routing turu; Medium ve High'da iki bağımsız ajan layout'u net net inceler (gereksiz köşe, dolaşma, stub, döngü…); ortak bulgular düzeltilir, farklı görüşler bir kez tartışılır, sonra Manager veya sen karar verirsin (REV-22).
- **Temiz üretim dokümanları:** her sayfada aynı antetle tek bir standart görünüm; verirsen logon, firma adın, imzan veya doküman numaran eklenir; dili sen seçersin (varsayılan İngilizce); her PDF ve çizim katmanı render edilip üst üste binen yazı için kontrol edilir (REL-05).
- **Sadece alınabilir parçalar:** NRND / Son Alım / EOL / Obsolete parçalar senin onayın olmadan kullanılmaz; stok kontrol edilir, BOM'a yazılır (`Lifecycle`, `Stock`, `Checked`) ve G1'den önce tekrar kontrol edilir; `check-bom` riskli parçada uyarı verir (DFM-17, REV-20).
- **Adım adım, önce şematik sonra PCB:** şematik kısa PCB notlarıyla biter. PCB sırasında şematik hatası bulunursa AI şematiğe döner, düzeltir, neyin neden değiştiğini sana anlatır (şematik kontrolü seçtiysen gösterip onayını bekler), Reviewer'a tekrar kontrol ettirir ve PCB'ye devam eder (SCH-16, LAY-33).
- **Gözle takip edilen şematik** (SCH-10, SCH-11, SCH-18): düz hatlar, telinin üstünde net adları, her projede aynı renk ve tek font standardı (şematik, serigrafi, diyagramlar; tablo `Hardware-Library/sheet-templates/README.md` içinde), içi fonksiyonel çizilmiş IC'ler.
- **Standart şematik sayfaları:** her sayfa aynı şablonu kullanır (yatay A4, KiCad `.kicad_wks` `Hardware-Library/sheet-templates/` içinde); başlık kutusu eksiksizdir (ad, kod, revizyon, varyant, sayfa x/y, tarih, tasarlayan, kontrol eden) ve sayfa sırası sabittir: kapak → içindekiler → blok diyagram → TOP LEVEL → güç → regülatörler → MCU → arayüzler → konnektörler → revizyon geçmişi (SCH-14, SCH-15, REV-18).

```mermaid
flowchart LR
    s1["1 · Kapak"] --> s2["2 · İçindekiler"] --> s3["3 · Blok<br/>diyagram"] --> s4["4 · TOP<br/>LEVEL"] --> s5["5… · Güç, MCU,<br/>arayüz, konnektör"] --> s6["Son · Revizyon<br/>geçmişi"]
```

- **Empedans şemada yazar:** her RF, saat, tek uçlu hızlı ve diferansiyel hattın yanında değeri yazar ("50 Ω RF", "90 Ω diff") ve İçindekiler sayfasında listelenir; `check-sch` bunları stack-up kaydıyla karşılaştırır. Hesaplanan hat, üreticinin empedans raporu ya da ölçüm gelene kadar "hesaplandı, ölçülmedi" sayılır (SCH-06, DIF-04).
- **Diferansiyel hatlar belli ve çift olarak çizilir:** şematikte yan yana çizilir, yanına "USB D+/D− · 90 Ω diff" gibi not yazılır ve EDA'nın çift olarak tanıyacağı isim verilir; PCB'de diferansiyel çift aracıyla sabit aralıkla çizilir, çift tablosu (empedans, uzunluk farkı) Reviewer'a verilir (SCH-13, DIF-09…11, REV-17).
- **Modüller için yerel tedarik:** AI ülkeni ve kartın nerede dizileceğini sorar. PCBA firmasının stokta tutmadığı bir modül veya parça için onu nereden alabileceğini sorar (yapabiliyorsa yerel mağazalara bakar), mümkünse stoktaki bir soket kullanır, footprint'i senin alacağın ürüne göre çizer (klonlar farklı olabilir) ve PCBA BOM'unda KULLANICI TEMİN EDER / DNP olarak işaretler (INT-56, INT-57, DFM-16).
- **Review yoğunluğu** G0'dan önce en son sorulur (INT-53). Riskli kartlarda (Aerospace, RF, batarya, SELV üstü gerilim) en az Orta.

  | Yoğunluk | Reviewer | Kontrol |
  | :--- | :---: | :--- |
  | 🟢 **Hafif / Light** | 1 | Sadece kritik kontroller |
  | 🟡 **Orta / Medium** (varsayılan) | 1 | Tam kontrol listesi |
  | 🔴 **Yüksek / High** | 2 bağımsız | Tam liste iki kez; ikisi de PASS vermeli |

- Kritik olmayan sorularda (logo, silkscreen yazıları, designator, imza) **"Sonra karar ver"** seçeneği vardır; kart üzerindeki kararlar en geç G0.5'te kesinleşir (INT-51).
- Silkscreen soruları (PCB-17…21): logo/ikon, kart kodu (silk/bakır, top/bottom), konnektör etiketi (pin no/net adı), designator (açık/gizli, boyut, konum), imza/easter egg. Silkscreen her yüzde çakışmasız olur (LAY-30).
- Çıktı seti (bölüm 09): Gerber, BOM, PnP, şematik PDF, Draftsman tarzı montaj çizimi (`_ASSY.pdf`), fab notu. Boş şablonlar `Manufacturing/templates/` içindedir; bring-up ve review checklist'leri de var.

</details>

## Kalite profilleri

Manager proje başında kartın seviyesini sorar. Profil kuralların sertliğini belirler; kullanıcı her varsayılanı değiştirebilir.

| Profil | Ne için | Ne değişir |
| :--- | :--- | :--- |
| 🧪 **Hobi** | Kişisel proje, prototip, en düşük maliyet | JLCPCB/PCBWay standart hattı, en az katman, ucuz ve kolay tedarik |
| 🏭 **Endüstriyel** | Sahada uzun süre güvenilir çalışma | −40…+85 °C komponent, giriş korumaları, uzun ömürlü ve çok kaynaklı parça |
| ✈️ **Aerospace (Havacılık)** | Uçuş, askeri, yüksek güvenilirlik | `Hardware-Rules.md` bölüm 08: IPC Class 3, derating, DO-160/MIL-STD isterleri, izlenebilirlik |

**Tasarım hedefi de seçilir (INT-48):** Maliyet öncelikli, Dengeli (fiyat/performans) veya Performans öncelikli. Varsayılan öneri: Hobi → Maliyet, Endüstriyel → Dengeli, Aerospace/askeri → Performans (kullanıcı maliyet hedefi vermediyse). Hiçbir hedefte güvenilirlik ve doğrulama maliyet için kısılmaz.

**RF, batarya ve Havacılık isteğe bağlıdır.** İlgisizse kuralları ve soruları tamamen atlanır. RF varsa band sorulur: RF-A (< 1 GHz), RF-B (1–6 GHz), RF-C (> 6 GHz).

## Proje yapısı

| Dosya / klasör | Amaç |
| :--- | :--- |
| `README.md`, `README.tr.md` | İngilizce ve Türkçe genel bakış |
| `AGENTS.md` | Tüm AI sistemleri için ortak çalışma talimatları; repo linkiyle başlayan AI bölümü |
| `llms.txt` | AI araçları için giriş dosyaları listesi |
| `agents/` | Platformdan bağımsız rol ve handoff talimatları |
| `.codex/`, `CLAUDE.md`, `.claude/agents/`, `GEMINI.md` | İsteğe bağlı Codex, Claude Code ve Gemini CLI adaptörleri |
| `Hardware-Rules.md` | Kural dizini ve aşamaya göre okuma seti |
| `rules/` | Bölüm bölüm teknik kurallar (00 intake … 10 batarya) |
| `Hardware-Roles.md` | Roller, iş akışı, review ve token politikası |
| `examples/` | Dolu örnek proje (`DR00001` USB-C LED kartı); CI her push'ta kontrol eder |
| `Simulation/` | Simüle edilen ya da ölçülen her blok için bir klasör: netlist, ham sonuç, sınırlı grafik |
| `Hardware-Library/` | Doğrulanmış symbol, footprint, 3D model, devre blokları, standart şematik sayfa şablonu (`sheet-templates/`) ve DRC kural örnekleri (`drc-rules/`) |
| `Hardware/` | Native EDA projesi (KiCad, Altium vb.) |
| `Mechanical/` | Projeye özel mekanik kaynaklar ve isteğe bağlı komple CAD assembly |
| `Review/` | İsteğe bağlı kullanıcı kontrolü için taslak PDF/görseller (SCH-08, LAY-32); git'e girmez |
| `docs/` | README görselleri |
| `Manufacturing/` | Onay sonrası üretilen dosyalar; `templates/` içinde boş BOM, PnP, şematik çıktı, montaj çizimi, fab notu ve checklist'ler |
| `Project-README.md` | Proje bilgi/ister/karar şablonu; Manager güncel tutar |
| `REVIEW_LOG.md` | Bağımsız review bulguları (`F-001` …) |
| `REVISION-HISTORY.md` | Revizyon geçmişi: ne değişti, neden, errata |
| `project/workflow-state.json` | Makine tarafından kontrol edilebilir iş akışı durumu |
| `scripts/projectctl.py` | Modelsiz onay, commit bağı, BOM/PnP, teslim listesi ve release kontrolü; `next` |
| `scripts/check_repo.py` | Şablon tutarlılık kontrolü: kural kimlikleri, dizin aralıkları, linkler, sürümler, CSV |
| `tests/`, `.github/workflows/` | Otomatik testler ve CI |
| `MCP-SETUP.md`, `examples/mcp/` | EDA programına ve AI istemcisine göre MCP kurulumu, örnek ayar |
| `CHANGELOG.md`, `LICENSE`, `CONTRIBUTING.md` | Sürüm geçmişi, MIT lisansı, katkı kuralları |

## İş akışı

```mermaid
flowchart TD
    I["Project Intake"] --> A{"Kullanıcı onayı G0"}
    A -->|"Onaylandı"| D["Designer: şematik"]
    D --> S["Reviewer: şematik kontrolü"]
    S -->|"REWORK"| D
    S -->|"PASS"| US["Şematiği kontrol etmek ister misin? evet: PDF/PNG + EDA'da aç"]
    US -->|"değişiklik"| D
    US -->|"Tamam / kontrol yok"| B{"PCB Intake onayı G0.5"}
    B -->|"Onaylandı"| P["Designer: PCB"]
    P --> R["Reviewer: PCB kontrolü"]
    R -->|"REWORK"| P
    R -->|"PASS"| UP["PCB'yi kontrol etmek ister misin? evet: PDF/3D + EDA'da aç"]
    UP -->|"değişiklik"| P
    UP -->|"Tamam / kontrol yok"| G{"Kullanıcı export onayı G1"}
    G -->|"Onaylandı"| E["Designer: çıktılar + check-bom + manifest"]
    E --> V["Reviewer: üretim kontrolü"]
    V -->|"REWORK: yalnız çıktı hatası"| E
    V -->|"REWORK: yerleşim değişmeli"| P
    P -.->|"PCB sırasında şematik değişikliği (LAY-33)"| D
    R -.->|"REWORK: şematik hatası (nadir)"| D
    V -.->|"REWORK: şematik hatası (nadir)"| D
    V -->|"PASS"| H["Manager: review kaydı + check-release + teslim"]
    classDef gate fill:#fff4d6,stroke:#d9a441,color:#1f2328
    classDef des fill:#e7f5ee,stroke:#2f9e6b,color:#1f2328
    classDef rev fill:#e6f0fa,stroke:#2b7bbf,color:#1f2328
    classDef user fill:#efe9ff,stroke:#6b5bd6,color:#1f2328
    classDef done fill:#fde8ec,stroke:#c0455a,color:#1f2328
    class A,B,G gate
    class D,P,E des
    class S,R,V rev
    class I,US,UP user
    class H done
```

Her Reviewer kontrolünün sonucu `PASS`, `REWORK` veya `BLOCKED` olur. `REWORK` çıkarsa Designer düzeltir, Reviewer etkilenen alanları tekrar kontrol eder. Üretim kontrolünde sorun yalnız çıktıdaysa sadece çıktılar yeniden üretilir; yerleşim değişmeliyse PCB aşamasına dönülür ve G1 yeniden alınır. PCB veya üretim kontrolünde şematik hatası bulunursa (nadir, kesikli oklar) şematiğe dönülür: şematik review, PCB güncellemesi ve review, G1 yeniden yapılır (şematik dosyası değişince `projectctl` eski kayıtları geçersiz sayar). `BLOCKED` durumunda eksik bilgi, araç veya onay gelene kadar akış durur.

**Release sırası (REL-04):** Manager teslim listesini kaydeder (`deliverables`) → Designer çıktıları üretir, `check-bom` ve en son `manifest` çalıştırır → Reviewer inceler → Manager `review manufacturing PASS` kaydeder (manifest hash'i saklanır) → `check-release`.

## Token ve fiyat/performans

- Ana oturum Manager'dır; yalnızca Designer ve Reviewer başlatılır (ikinci Reviewer yalnızca High yoğunlukta).
- AI her aşamada yalnızca `Hardware-Rules.md` içindeki "Reading set by stage" (aşamaya göre okuma seti) tablosundaki dosyaları okur.
- Basit işler önce deterministik araç ve script ile çözülür (`projectctl.py`, `check-bom`).
- Varsayılan model/efor düşük maliyetlidir; zor teknik işler için uygun model seçilir.
- Doğrulanmış kütüphane girişleri yeniden kullanılır; kontrol raporları kısa tutulur.

### Model seçimi ve platform adaptörleri

Model adları ve sağlayıcı sabitlenmemiştir. Economy, Standard ve Advanced seviyelerini mevcut istemcideki seçeneklere göre eşleştir.

| Ortam | Kullanım |
| :--- | :--- |
| Codex | İsteğe bağlı `.codex/` ayarları; Manager ana oturum, Designer/Reviewer custom agents. |
| Claude Code | `CLAUDE.md` ortak kuralları içe aktarır; `.claude/agents/` aynı uzman rollerine yönlendirir. |
| Gemini CLI | `GEMINI.md` ortak kuralları içe aktarır. |
| DeepSeek ve diğerleri | İstemci ajan/araç desteği sağlıyorsa aynı rol tanımlarını kullan; aksi halde [agents/README.md](agents/README.md) içindeki manuel görev aktarımı. |

Reviewer'ın yazmaması bir rol kuralıdır, ayrı bir işletim sistemi sandbox'ı değildir. Resmi adaptör referansları: [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [Claude Code subagents](https://code.claude.com/docs/en/sub-agents), [Claude Code project instructions](https://code.claude.com/docs/en/memory), [Gemini CLI context files](https://geminicli.com/docs/cli/gemini-md/).

### AI değiştirirken kaldığın yerden devam et

Proje tek sohbette kalır; AI seni yeni bir sohbet açmaya yönlendirmez (AI-10). AI'ı kendin değiştirirsen yeni oturumda `AGENTS.md`, atanacak rol ve mevcut `Project-README.md`, `project/workflow-state.json`, `REVIEW_LOG.md` üzerinden ilerle; `projectctl.py next` sıradaki adımı söyler. Bir modeli Designer, başka bir modeli Reviewer olarak kullanabilirsin; önceki onaylar ve gerçek review kayıtları korunur.

## EDA & MCP entegrasyonu

Şablon belirli bir EDA veya MCP sunucusuna bağımlı değildir. MCP, native CLI, scripting/API veya GUI kullanılabilir. AI önce hangi EDA programını kullandığını sorar, sonra uygun MCP sunucusunu kurmayı önerir (sadece bu proje için ya da tüm projeler için); yalnızca sen evet dersen kurar ve proje başına tek EDA MCP sunucusu kullanır (INT-54). Adımlar: [MCP-SETUP.md](MCP-SETUP.md).

| EDA | Entegrasyon seçenekleri ve kaynaklar |
| :--- | :--- |
| KiCad | [Native CLI](https://docs.kicad.org/10.0/en/cli/cli.html), [IPC API](https://dev-docs.kicad.org/en/apis-and-binding/ipc-api/index.html), [KiCAD-MCP-Server](https://github.com/mixelpixx/KiCAD-MCP-Server), [Seeed kicad-mcp-server](https://github.com/Seeed-Studio/kicad-mcp-server) |
| Altium Designer | [Resmi MCP Server](https://docs.developer.altium.com/ad-mcp-docs/), [altium-mcp](https://github.com/coffeenmusic/altium-mcp), [scripting](https://www.altium.com/documentation/altium-designer/scripting) |
| KiCad ya da Altium (isteğe bağlı, hesap ister, tam yerel değil) | [CopperPilot CLI](https://github.com/CopperPilot/copper-pilot-cli) |
| EasyEDA Pro | [Resmi Extension API](https://prodocs.easyeda.com/en/api/guide/) ve [üçüncü taraf MCP örneği](https://github.com/vlab-software/easyeda_mcp) |
| Autodesk EAGLE (eski) | Autodesk, EAGLE'ı Haziran 2026'da sonlandırdı. Yalnızca mevcut projeleri okumak veya KiCad/Fusion'a taşımak için kullan. |

MCP sürümü, EDA uyumu ve gerçek araç fonksiyonları proje başında doğrulanır. Reviewer MCP kullanırken yalnızca okuma araçlarıyla çalışır (REV-13).

**[KiCAD-MCP-Server](https://github.com/mixelpixx/KiCAD-MCP-Server) kullanırken:**
- `stable` dalı, v2.9 veya üstü kullan.
- Token tasarrufu için `KICAD_MCP_TOOLBOXES=core` ile başla.
- Reviewer için `KICAD_MCP_OPERATING_MODE=readonly`, yalnız export için `manufacturing`.
- Karma routing (LAY-14): kritik netler elle çizilip kilitlenir, kalanı autorouter (Freerouting) `autoroute` ve `routeNets`/`excludeNets` ile çizer; önce `check_freerouting`.
- Şematik düzenlerken dosya KiCad'de açık olmasın.
- `KICAD_MCP_DEV=1` logu `logs/` klasörüne yazar; klasör `.gitignore` içindedir.

**[altium-mcp](https://github.com/coffeenmusic/altium-mcp) kullanırken:**
- Readonly modu yoktur; Reviewer yalnız `get_*`, `check_*`, `run_drc`, ERC, `preview_eco`, `compare_netlist` kullanır.
- Stack-up, empedans, diff pair ve length matching kuralları Altium'da elle girilir.
- `route_connections` autorouter'dır; kritik hatlarda kullanılmaz (LAY-14). `run_altium_script` her kullanımda kullanıcı onayı ister.
- `git pull`/`checkout` öncesi dokümanları kaydet ve kapat. OutJob çıktı yolunu `Manufacturing/<rev>/` yap; `*.OutJob` değişikliği tasarım değişikliği sayılmaz.
- Altium tasarım dosyaları binary'dir; aynı dosyayı aynı anda tek kişi düzenler.

## Yerleşim ve routing

<p align="center"><img src="docs/assets/layout-rules.tr.svg" alt="Kaçın ve yap örnekleri: via'da yol genişliği, routing, silkscreen, polygon" width="100%"></p>

`Hardware-Rules.md` bölüm 04 (`rules/04-schematic-layout.md`):

| Grup | Kurallar | Kısaca |
| :--- | :--- | :--- |
| Şematik | SCH-01…SCH-18 | Bloklar, datasheet, güç ağacı (PI), pin bazlı decoupling, SI hazırlığı, kısıt işaretleme, 0 Ω / DNP opsiyonu, kullanıcı kontrolü, okunurluk, diferansiyel çiftler, sayfa şablonu ve sırası |
| Genel | LAY-01…LAY-07 | Decoupling, güç hattı, bölgeleme, referans düzlemi, 45°, test point, silkscreen |
| Yerleşim | LAY-08…LAY-13, LAY-35 | Referans layout, yerleşim sırası, giriş koruması, switching döngüsü, kristal, termal, hizalama; önce yerleşim sana gösterilir, routing ancak senin onayınla |
| Routing | LAY-14…LAY-24 | Routing sırası, net class ve IPC-2152, katman kullanımı, bölünmüş düzlem, clock aralığı (3W merkezden), analog GND, güç dağıtımı, yüksek gerilim, pad girişi/teardrop, en kısa doğrudan yol, onaylı free-angle |
| SI / PI | LAY-25…LAY-29 | Decoupling döngüsü, kritik uzunluk, empedans eşleştirme, length/delay matching, bitiş kontrolü |
| Silkscreen, 3D ve değişiklik | LAY-30…LAY-34 | Her yüzde çakışmasız silkscreen; işaretleme kararlarının uygulanması; kullanıcı PCB kontrolü; layout sırasında şematik değişikliği; her parça için 3D model |

Özel üretim istenmediyse JLCPCB ve/veya PCBWay standart kabiliyetleri esas alınır (DFM-00).

## Batarya, RF ve High-Speed

- **Batarya (bölüm 10, BAT-01…08):** Kart pille çalışıyor veya batarya şarj ediyorsa açılır: koruma, şarj IC, NTC, layout, uyku akımı, testler.
- **RF ve high-speed (bölüm 05):** Kontrollü empedans, SI/PI profili ve banda göre RF kuralları (RF-01…RF-10). Düşük hızlı kartlarda N/A. Şablon tek başına RF performansını garanti etmez.

## Yerel kontrol komutları

Python 3.10+ yeterlidir; ek paket, API anahtarı veya LLM çağrısı gerekmez. **Windows, macOS ve Linux**'ta aynı çalışır (CI her push'ta üçünde de test eder).

<details><summary><b>Komutları göster</b></summary>

| İşletim sistemi | Python kurulumu | Komut |
| :--- | :--- | :--- |
| 🪟 Windows | python.org kurulumu veya `winget install Python.Python.3.12` | `python` (veya `py`) |
| 🍎 macOS | `brew install python` veya python.org kurulumu | `python3` |
| 🐧 Linux | dağıtım paketi (`apt install python3`, `dnf install python3`) | `python3` |

Aşağıdaki örnekler `python` kullanır; macOS/Linux'ta `python` bulunamazsa `python3` yaz.

```bash
python scripts/projectctl.py next            # sıradaki eksik adım ve komutu
python scripts/projectctl.py status
python scripts/projectctl.py check-layout
python scripts/projectctl.py check-export
python scripts/projectctl.py check-bom
python scripts/projectctl.py export-bom Review/R01/DR00627-R01_BOM_source.csv --logo logo.png --info "Designed=Dogu" --info "Build qty=5"
python scripts/projectctl.py export-pnp Review/R01/board-pos.csv --bom Manufacturing/R01/DR00627-R01_BOM.csv --logo logo.png
python scripts/projectctl.py collect-outputs --gerber Review/R01/gerber --step Review/R01/board.step --sch Review/R01/sch.pdf
python scripts/projectctl.py autoroute Review/R01/board.dsn --passes 20
python scripts/projectctl.py pinmap Review/R01/board.net --ref U1
python scripts/projectctl.py block-diagram Hardware/block-diagram.json --kicad Hardware/block-diagram.kicad_sch
python scripts/projectctl.py control-diagram Hardware/control-diagram.json --kicad Hardware/
python scripts/projectctl.py make-symbol Hardware/symbols.json --out Hardware/functional.kicad_sym
python scripts/projectctl.py check-sch Hardware/board.kicad_sch
python scripts/projectctl.py sch-pdf Hardware/board.kicad_sch
python scripts/projectctl.py check-silk Hardware/board.kicad_pcb
python scripts/projectctl.py sparam Simulation/match/match.s2p --limit "S11<-10@860M-876M"
python scripts/projectctl.py sim-plot Simulation/buck/startup.txt --unit V --limit "V(out)<3.6"
python scripts/projectctl.py check-current Hardware/board.kicad_pcb --net "+5V=2.5" --net "VIN=3"
python scripts/projectctl.py check-netlist Hardware/board.net Hardware/board.kicad_pcb
python scripts/projectctl.py cost Hardware/bom.csv --qty 1,10,100
python scripts/projectctl.py check-place Hardware/board.kicad_pcb --edge 3
python scripts/projectctl.py pattern Simulation/antenna/far-field.csv --min-peak 2
python scripts/projectctl.py field-map Simulation/antenna/current.csv --unit A/m
python scripts/projectctl.py analysis-report
python scripts/projectctl.py derating
python scripts/projectctl.py tolerance
python scripts/projectctl.py bring-up --board Hardware/board.kicad_pcb
python scripts/projectctl.py diff eski.net yeni.net
python scripts/projectctl.py power-budget Hardware/power-tree.json
python scripts/projectctl.py gerber-preview Review/R01/gerber
python scripts/projectctl.py impedance Hardware/stackup.json
python scripts/projectctl.py check-length Hardware/board.kicad_pcb --stackup Hardware/stackup.json
python scripts/projectctl.py check-release
python -m unittest discover -s tests -v
python scripts/check_repo.py
```

Kayıtlar için JSON'u elle düzenleme; komutları kullan. `--revision` değeri her zaman `design_revision` ile aynıdır (ör. `R01`). Tam sıra [project/README.md](project/README.md) içindedir; kısa hali:

```bash
python scripts/projectctl.py set project_name "Sensör kartı"
python scripts/projectctl.py set project_code DR00627
python scripts/projectctl.py set design_revision R01
python scripts/projectctl.py set requirements_revision REQ-1
python scripts/projectctl.py set review_depth Medium
python scripts/projectctl.py approve G0 --revision REQ-1 --evidence "Kullanıcı onayı" --by "<isim>"
python scripts/projectctl.py stop block-diagram OK --evidence "Kullanıcı: blok diyagram tamam"
python scripts/projectctl.py review schematic PASS --revision R01 --evidence "REVIEW_LOG.md, R01 şematik"
python scripts/projectctl.py set pcb_requirements_revision PCB-1
python scripts/projectctl.py approve G0.5 --revision PCB-1 --evidence "Kullanıcı PCB onayı"
python scripts/projectctl.py review pcb PASS --revision R01 --evidence "REVIEW_LOG.md, R01 PCB"
python scripts/projectctl.py audit
python scripts/projectctl.py approve G1 --revision R01 --evidence "Kullanıcı export onayı"
python scripts/projectctl.py deliverables BOM PnP Gerber SCH ASSY FAB
python scripts/projectctl.py manifest
python scripts/projectctl.py review manufacturing PASS --revision R01 --evidence "REVIEW_LOG.md, R01 üretim"
python scripts/projectctl.py check-release
python scripts/projectctl.py block F-001
python scripts/projectctl.py revoke G1     # onayı PENDING'e döndürür
```

- **Commit bağı:** Proje git deposuysa `approve` ve `review` o anın commit'ini kaydeder. Review'dan sonra `Hardware/` altında değişiklik veya git'e eklenmemiş yeni dosya olursa kapı kapanır. Tasarım commit edilmeden `review ... PASS` veya `approve G1` kaydedilmez.
- **Git olmadan:** proje düz bir yerel klasörde de çalışır (zip indirme, git yok); AI istemcisiyle ya da sadece terminalle. Kayıtlar her zaman tasarım dosyalarının SHA-256 özetini de saklar; sonradan değişiklik olursa (git sonradan kaldırılsa bile) kapı yine kapanır. EDA yedek ve kilit dosyaları sayılmaz.
- **Otomatik commit yok:** `projectctl.py` hiçbir zaman commit veya push yapmaz; AI her commit'ten önce sana sorar, push'u sadece sen istersen yapar (AI-11). Commit'lerde sadece senin ismin olur; AI kendini yazar veya ortak yazar (co-author) olarak eklemez, katkıda bulunanlarda AI görünmez.
- **Manifest bağı:** `review manufacturing PASS` manifestin hash'ini saklar; manifest sonradan yeniden üretilirse `check-release` yeniden review ister.
- **Teslim listesi:** `deliverables` içindeki her çıktı (`<kod>-..._BOM.csv`, `_Gerber.zip` …) release'te bulunmalıdır.
- **`check-bom`:** BOM ile PnP eşleşmesi, Qty, DNP, MPN, `R1-R3` aralıkları, sayısal koordinatlar; muadil eksikse uyarır. Noktalı virgüllü veya UTF-8 olmayan CSV'de açık hata verir.

Yeni projede `check-layout`, `check-export` ve `check-release` komutlarının başarısız olması normaldir. Araç kayıtların tutarlılığını doğrular; onayın gerçekliğini veya kartın elektriksel doğruluğunu kanıtlamaz ve tasarımdan Gerber veya PnP üretmez (aşağıdaki isteğe bağlı yardımcılar sadece EDA'nın çıkardığı dosyaları dönüştürür ve adlandırır).

**`export-bom` (isteğe bağlı yardımcı):** kontrol edilmiş tek bir BOM CSV'sinden bölüm 09 düzeninde release BOM setini üretir: gruplu satırlar, doğal designator sırası, DNP en altta, sadece designator, üretici, MPN, adet ve muadil içeren tedarikçi BOM. CSV'ler için ek bir şey gerekmez; şablondan Excel için `pip install openpyxl` (logo için `pip install pillow`), PDF için LibreOffice gerekir. Eksik olan atlanır ve not düşülür, hata vermez; böylece her AI ve işletim sisteminde çalışır. Terminal yoksa AI şablonları elle doldurur. Var olan dosyaların üzerine `--force` olmadan yazmaz.

**`export-pnp` ve `collect-outputs` (isteğe bağlı yardımcılar, her EDA aracı):** `export-pnp` KiCad (`.pos`/`.csv`), Altium, EasyEDA, OrCAD/Allegro, Eagle/Fusion (`.mnt`/`.mnb`) veya designator, X, Y, rotasyon ve taraf kolonları olan herhangi bir CSV/TXT pick-and-place çıktısını okur (mm, mil veya inch; başlık satırları ve UTF-16 sorun değil). `--bom` ile DNP parçaları çıkarır, açıklama ve kılıfı BOM'dan alır ve BOM ile PnP'nin tuttuğunu kontrol eder; `_PnP.csv/.txt/.xlsx/.pdf` yazar (önce Top, doğal sıra). Rotasyonlar EDA'nın verdiği gibi kalır; montajcının önizlemesinde kontrol et. `collect-outputs` EDA'nın çıkardıklarını (Gerber + drill klasörü veya zip, STEP, şematik/montaj PDF'i, fab notu, 3D görseller) standart isimlerle koyar: `_Gerber.zip` (üst/alt bakır, outline veya drill eksikse uyarır), `.step`, `_SCH.pdf`, `_ASSY.pdf`, `_FAB`, 3D görseller `Review/<rev>/` içine. Sadece KiCad'de dosyaları kendisi de çıkarabilir (`--kicad-pcb`, `--kicad-sch`, `kicad-cli` kullanır; render için KiCad 9+). İkisi de tasarım dosyalarını açmaz ve değiştirmez.

**`autoroute` (isteğe bağlı yardımcı, her EDA aracı):** senin (veya MCP sunucusunun) çıkardığı Specctra `.dsn` üzerinde Freerouting'i arayüzsüz çalıştırır ve geri alınacak `.ses` dosyasını yazar; kaç net'in çizildiğini ve via sayısını raporlar. Freerouting'i her zaman çevrimdışı çalıştırır (kullanım verisi gönderilmez). Freerouting JAR ve onun Java'sı gerekir (2.4+ için Java 25, eskiler için Java 21; komut bunu JAR'dan okur) (`--jar`, `FREEROUTING_JAR` veya `~/.kicad-mcp/freerouting.jar`); hiçbir şey indirmez, eksik olanı açıklar. Sadece kötü kısmı yeniden çizmek için: o parçaları sil, kalanını kilitle, DSN'i tekrar çıkar ve yeniden çalıştır.

**`pinmap` (isteğe bağlı yardımcı, her EDA aracı):** KiCad netlist'ini, Protel netlist'ini (Altium, EasyEDA, OrCAD …) veya Ref, Pin, Pin name ve Net kolonlu bir CSV'yi okur; seçilen parça için `<prefix>_PinMap.csv` ve `<prefix>_pins.h` yazar. GPIO numarası pin adından alınır (`IO21`, `PA5`, `P1.04`); numarası olmayan pin tahmin edilmez, yorum satırı olarak kalır. Protel netlist'inde pin adı yoktur; numaraları istiyorsan CSV kullan. `--connectors` her konnektörün pin ve net tablosunu `<prefix>_Connectors.md` olarak yazar (kablo ve karşı konnektör için).

**`check-current`, `check-netlist`, `cost`:** `check-current` KiCad kartındaki güç hatlarının ve via'ların taşıdıkları akıma yetip yetmediğini kontrol eder (IPC-2221 formülü). `check-netlist` şematik netlist'ini kartla pin pin karşılaştırır: eksik parça, açık pin, bölünmüş net, kısa devre; şase halkası bir yerde açıksa (dönmediği köşe veya girinti; şase netindeki konnektör gövde pad'leri kapalı sayılır) veya dikiş via'ları eksikse onu da bildirir. `cost` BOM'dan birkaç üretim adedi için kart başına parça maliyetini toplar. `check-current` bakır dökümlerini de, pad ile dökümün gövdesi arasındaki en dar yerine göre değerlendirir (ızgara tahmini).

**`analysis-report` (bütün sonuçlar tek sayfada):** bütün simülasyon ve ölçüm görsellerini (`sim-plot`, `sparam`) ve güç, derating, tolerans tablolarını tek bir HTML dosyasında toplar: `Review/<rev>/<prefix>_ANALYSIS.html`. Üstte özet tablo, altında her sonuç gerçek değerleri ve PASS / FAIL ile. İnternet ve betik gerektirmez; her tarayıcıda açılır, PDF olarak yazdırılır. Adı `<prefix>_SIM-*.png` olan resimler (simüle edilen 3D model, alan, yüzey akımı) aynı sayfada gösterilir.

**`pattern` (anten ışıma deseni):** açı / dBi tablosundan (örneğin openEMS uzak alan çıktısı) kutupsal grafik çizer; tepe kazanç, 3 dB hüzme genişliği ve PASS / FAIL ile: `pattern far-field.csv --min-peak 2 --limit "E-plane<-10@150-210"`. Theta / phi / dBi tablosu verilirse 3B şekli çizer.

**`field-map` (kart üzerinde alan, akım veya sıcaklık):** x / y / değer tablosundan renk haritası çizer, en yüksek noktayı işaretler ve `--max` sınırını değerlendirir. Analiz raporunda 3B desen ve alan haritası fareyle döndürülebilir (internet gerekmez).

**Routing öncesi ve sonrası (HS-04):** alan simülasyonu iki kez koşulur: önce yapıyı boyutlandırmak için, sonra routing'i bitmiş gerçek bakırla. `sparam`, `sim-plot`, `pattern` ve `field-map` komutlarında `--stage pre-layout|post-layout|measured` sonucu raporda etiketler. `check-netlist` teardrop sayısını da verir (LAY-22).

**`check-route` (dolambaçlı hat, yamuk bakır):** her hattın uzunluğunu pad'leri arasındaki doğrudan mesafeyle karşılaştırır (1,5 katını aşan adıyla yazılır), kısa basamaklı merdivenleri, düz hattaki küçük kırıkları ve çizilen dış hattı çok köşeli ya da 45° dışı kenarlı dolguları bulur: `check-route board.kicad_pcb --skip "DDR_*"`.

**Silkscreen görünümü (LAY-30):** işlev etiketleri (LED, buton, konnektör, besleme hattı, kart adı) ters yazılır: dolu kutu, içinden dar harfli yazı (1,0 × 0,75 mm) oyulmuş. Designator'lar düz ve küçüktür: 0,8 × 0,8 mm. `check-silk` düz kalan etiketleri ve büyük designator'ları not eder. Şase halkası çerçeve gibi görünür: çıplak kaplamalı metal, tek genişlik, eşit aralıklı via sırası, montaj delikleri halkaya bağlı (GND-03).

**`derating`, `tolerance`, `diff`, `bring-up`:** `derating` zorlanan her parçanın sınır değerini devrenin ona yüklediği değerle karşılaştırır (`Hardware/derating.json`). `tolerance` bölücü, filtre ve eşikleri formülden ve her değerin toleransından en kötü köşelerde hesaplar (`Hardware/tolerance.json`). `diff <eski> <yeni>` iki netlist, iki BOM veya iki KiCad kartı arasındaki farkı listeler. `bring-up` güç ağacından beklenen gerilimler, akım sınırı ve ölçüm noktalarıyla ilk enerji verme planını yazar. `check-place --edge 3` kart kenarına fazla yakın parçaları listeler.

**`check-place`, `power-budget`, `gerber-preview`:** `check-place` her besleme pininden en yakın kondansatöre olan mesafeyi ölçer, test noktası olmayan besleme hatlarını ve 3D modeli olmayan parçaları listeler, fiducial'ları sayar (KiCad kartı). `power-budget` `Hardware/power-tree.json` dosyasını yüklerden girişe doğru toplar: hat yükü, regülatör payı, ısı ve jonksiyon sıcaklığı. `gerber-preview` bir klasördeki gerçek Gerber ve drill dosyalarını üstten ve alttan çizer, eksik katmanı ve kart sınırının dışına taşan katmanı söyler (her EDA aracı).

**Başka EDA araçlarının kartları:** kart kontrolleri (`check-length`, `check-current`, `check-netlist`, `check-place`, `check-silk`) KiCad 10 kuruluysa Altium, Eagle, PADS, CADSTAR ve P-CAD kartını da alır: kart geçici bir KiCad kopyasına çevrilir, asıl dosya sadece okunur. EasyEDA: önce Altium olarak dışa aktar.

**`sparam` ve `sim-plot` (simülasyon sonuçları):** `sparam` bir Touchstone dosyasından (`.s1p`, `.s2p`: simülasyon, üretici verisi ya da VNA) Smith chart, dB grafiği ve GEÇTİ/KALDI tablosu çizer; `sim-plot` SPICE eğrilerini sınırlarıyla çizer. Aynı sabit stil; dosyalar `Simulation/<blok>/` içinde durur ve simülasyonu ayrı bir gözden geçirici kontrol eder (VER-08, RF-09).

![S-parametre örneği](docs/assets/sparam-example.svg)

**`impedance` ve `check-length` (kontrollü hatlar):** `Hardware/stackup.json` üreticinin gerçek katman yapısını (her katmanın kalınlığı ve Er değeri) ve hedefleriyle hatları tutar. `impedance` katman katman genişlik ve aralık verir (dışta microstrip, içte stripline, topraklı eş düzlemli); bu ilk değerdir, üreticinin hesaplayıcısıyla doğrulanır. `check-length` KiCad kartını ölçer: çift ve grup uzunluk eşleme, gecikme, çizilen genişlik ve aralığın kayıtla uyumu; hat tablosunu yazar. `"bends": "arc"` işaretli RF hatlarında 45°/90° köşeleri ve genişliğin 3 katından dar yayları da bulur. RF kuralları ayrıca RF bakırı üstünde açık lehim maskesini, baskılı filtre ve bölücüleri, faz kıvrımlarını ve baskılı L/C'yi, bias beslemesini ve DC bloğu, RF via geçişini, geniş pad altı düzlem boşaltmayı, baskılı anteni, laminat seçimini, PA ısısını, RF portunda ESD'yi, ölçüm konnektörü ve thru hattını, ekranlı bölmeleri, ekran kutularını ve via dikişini kapsar (RF-03…RF-10). `check-length` kayıttaki her hattın altına da bakar: referans katmanda dolu düzlem var mı, hat bölünmüş düzlemin üstünden geçiyor mu, her katman değişiminin 2 mm yakınında dönüş via'sı var mı, via'nın kullanılmayan ucu (stub) ne kadar ve hangi frekansta rezonansa girer.

**`check-silk` (isteğe bağlı yardımcı, KiCad kartları):** pad'e binen, parça altında kalan, başka yazıya binen, kart kenarına veya açık bakıra gelen ya da başka parçaya daha yakın duran yazıları bulur; her designator için PCB-20 sırasına göre boş bir yer önerir. `.kicad_pcb` dosyasını sadece okur. Standart fontta olmayan veya 0.8 mm'den alçak yazıyı da bildirir. Yazı boyutu tahminidir; son kontrol yine DRC ve render'dır.

**`block-diagram`:** kısa bir JSON listesinden blok diyagramı SVG, PNG (`pip install pillow` ister) ve KiCad sayfası olarak çizer. Diğer EDA araçlarında SVG veya PNG kullanılır.

**`control-diagram`:** sadece kart gerektiriyorsa, aynı stilde: kontrol döngüleri (referans, kontrolcü, sistem, sensör geri beslemesi), akış şeması (açılış ve hata kararları) ve RF sinyal zinciri (anten, LNA, filtre, mikser, LO, PA).

![RF sinyal zinciri örneği](docs/assets/rf-chain-example.svg)

![Blok diyagram örneği](docs/assets/block-diagram-example.svg)

**Şablon imzası:** bu şablonlarla üretilen çizimlerde, BOM/PnP dosyalarında ve 3D görüntülerde minik gri `TA2DOU d0ukan` yazar (şablonun yazarı); dosya özelliklerinde de vardır (PDF, XLSX, PNG). Kartın üstünde, Gerber, STEP ve CSV dosyalarında yoktur.

**`check-sch` (isteğe bağlı yardımcı, KiCad):** düz gitmesi gerekirken kırılan hatları, dolambaçlı yolları, telinin dışında kalan net adlarını, ters GND'yi, üst üste yazıları, parça veya tel üstüne gelen notları, fazla ya da uzun not yazılarını ve içi boş IC kutularını bulur; her biri için çözüm yazar. Stack-up kaydı varsa (şemanın yanındaki `stackup.json` ya da `--stackup`) empedansı önemli her hattın şemada olduğunu ve yanında empedans notu taşıdığını da kontrol eder ("50 Ω RF", "90 Ω diff", SCH-06) ve İçindekiler sayfası için hat listesini yazar. Sayfalar temiz değilse `sch-pdf` uyarır. Empedans notu hattın yanında olmalıdır (60 mm içinde), netlere net class verilmiş olmalıdır; `--list-into contents.kicad_sch` hat listesini İçindekiler sayfasına yazar (bir yardımcının tasarım dosyasını değiştirdiği tek durum).

**`make-symbol` (KiCad):** IC'nin içini fonksiyonel gösteren semboller çizer, datasheet'e daha az bakarsın:

![İçi fonksiyonel IC sembolleri](docs/assets/symbol-example.png)

**`sch-pdf` (isteğe bağlı yardımcı):** kapakla başlayan tek şematik PDF'i. KiCad her zaman ana sayfayı başa koyar; bu komut `kicad-cli` ile çıkarır ve sayfaları numara sırasına dizer. Başka EDA aracında PDF'i ve sırayı ver: `sch-pdf dosya.pdf --order 2,3,1,4`. Bazı PDF'ler `pip install pypdf` ister; komut bunu söyler.

</details>

## Büyük dosyalar

STEP modelleri ve zip çıktıları büyüdükçe kendi proje kopyanda Git LFS kullanmayı düşün: `git lfs install` ve `git lfs track "*.step" "*.zip"`. Şablon LFS'i varsayılan olarak açmaz.

## Donanım kütüphanesini büyütme

[Hardware-Library/README.md](Hardware-Library/README.md) dosyasındaki kayıt yöntemine ve ortak footprint katman haritasına (DFM-15) göre yalnızca doğrulanmış, lisansı uygun ve tekrar kullanılabilir varlıkları ekle.

> Bu şablon hazır bir PCB tasarımı değildir. EDA yazılımı, üretici, bileşen seçimleri, elektriksel tasarım ve gerçek doğrulamalar her proje için ayrıca belirlenir. AI aracının izinleri mevcut oturum ve kullanıcı kararlarıyla sınırlıdır.
