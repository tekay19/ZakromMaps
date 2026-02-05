Sistemi tasarlarken en büyük farkı **tarama mantığında** yarattık.

Tüm Avrupa’yı tek parça görmek yerine, devasa bir **ızgara (grid) sistemine** böldük.

Her kareyi ayrı ayrı, adeta bir  **büyüteçle inceliyoruz** .

Google’ın 20 sonuç sınırına takılmamak için “tek seferde bak, geç” mantığını tamamen bıraktık.

Eğer bir bölge çok yoğunsa — mesela Berlin-Mitte gibi — sistem bunu kendi kendine fark ediyor ve o alanı  **daha küçük karelere bölüyor** .

Yetmezse bir kez daha bölüyor.

Böylece en dar sokaktaki, en küçük kafe bile gözden kaçmıyor. Gerçekten **incik cıncık** ediyoruz.

---

Veri tarafında ise sistemi **iki katmanlı** kurduk.

İlk katmanda Google API’den temel ama güvenilir veriyi alıyoruz:

işletme adı, net konum, puanı ve varsa resmi web sitesi.

Bu bizim  **omurgamız** .

İkinci katmanda iş asıl değerli hale geliyor.

Bulduğumuz web sitelerine otomatik olarak bot gönderiyoruz.

İletişim, künye, hakkımızda gibi sayfaların içine girip Google’ın vermediği bilgileri çıkarıyoruz.

E-posta adresleri, Instagram, TikTok, LinkedIn gibi sosyal medya linkleri…

Yani sadece “bu işletme kim” demiyoruz,

**“bu işletmeye nasıl ulaşırım” sorusunun cevabını da hazır veriyoruz.**

Bir müdüre bunu çok net anlatabilirsin:

> “Sadece haritadaki noktaları toplamıyoruz, doğrudan temas edilebilir firmalar çıkarıyoruz.”

---

Altyapıyı da baştan sona **ölçeklenebilir** olacak şekilde kurduk.

Şu an aynı anda birden fazla Google API anahtarı kullanabiliyoruz.

Bu sayede hem hızı 3-4 kat artırdık hem de günlük limitlere takılmadan

**tüm Almanya gibi devasa alanları günler içinde** tarayabiliyoruz.

Bir de işin “unutmayan” tarafı var.

Sistem hangi noktanın en son ne zaman tarandığını biliyor.

60 gün sonra otomatik olarak o bölgeye tekrar bakıyor:

* kapanan işletmeleri güncelliyor
* yeni açılanları ekliyor

Yani bu bir defalık liste değil,  **canlı ve sürekli güncel bir veri havuzu** .
