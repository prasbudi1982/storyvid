"""Format naskah untuk generate draft: menentukan GAYA PENULISAN hasil AI (cerita, edukasi, drama, vlog, dst).

Tiap format punya:
  label / desc  tampil di dropdown UI
  prompt        arahan penulisan yang ditambahkan ke system prompt (mengalahkan aturan gaya umum bila bertabrakan)
  style         "rich"   = narasi bergaya (wajib **bold** + "kutipan" tiap scene, seperti bawaan lama)
                "plain"  = bold boleh (istilah penting) tapi kutipan tidak diwajibkan
                "dialog" = naskah percakapan bertanda [Nama]; tanpa bold/kutipan wajib, tanpa narasi
Format kosong ("") = otomatis: AI menyesuaikan dengan tema (perilaku lama).
"""

_COMMON = (
    "Aturan tetap: output tetap JSON sesuai skema; maksimal 5 scene; setiap kalimat maksimal 120 karakter; "
    "field \"title\" hanya tampil di layar (tidak diucapkan). Karena teks dibacakan suara (TTS): jangan pakai tanda kurung "
    "untuk arahan panggung, emoji, singkatan aneh, atau hashtag; tulis angka dan istilah dengan cara yang enak diucapkan."
)

FORMATS = {
    "film": {
        "label": "Film pendek (adegan visual)",
        "desc": "Naskah untuk mode film: tiap kalimat satu adegan yang terlihat, dialog bernama, satu tempat per scene.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai NASKAH FILM PENDEK untuk dibuat menjadi klip video (TANPA narator dan tanpa voice over: yang tidak terlihat atau "
            "tidak diucapkan tokoh tidak akan ada di video). Aturan: (1) setiap kalimat = satu adegan atau gerakan yang TERLIHAT kamera "
            "(aksi, tempat, ekspresi, benda), ditulis dalam waktu sekarang atau lampau yang konsisten; (2) ucapan tokoh ditulis dengan tanda "
            "kutip dan nama pembicara jelas dalam kalimat yang sama (kata Ibu, sahut Raka), singkat (maks 14 kata), saling menanggapi; "
            "(3) DILARANG isi pikiran atau perasaan yang tidak bisa difilmkan ('ia merasa', 'batinnya', 'ia teringat'): tunjukkan lewat "
            "ekspresi, gerak, atau ucapan; (4) SATU tempat dan SATU waktu per scene, tanpa lompatan waktu di dalam scene (pindah tempat atau "
            "waktu = scene baru); (5) maksimal 2-3 tokoh per scene, nama dan ciri visual (usia, pakaian) disebut singkat saat pertama muncul "
            "dan konsisten; (6) 4-6 kalimat per scene (sekitar 2 kalimat per klip 8-10 detik); (7) tanpa penjelasan, ceramah, data, atau "
            "refleksi; (8) KESINAMBUNGAN: kalimat pertama tiap scene menyebut tempat dan siapa yang ada di sana; tempat yang sama di scene "
            "berbeda ditulis dengan nama dan ciri yang sama (mis. selalu 'lobi gedung kaca'), hanya waktu atau cahayanya yang berubah; "
            "pakaian dan benda penting tokoh (name tag, map berkas, flashdisk) tetap sama antar scene kecuali ceritanya mengubahnya; "
            "(9) bila satu orang memakai dua nama atau menyamar, SATU orang tetap satu wajah: saat identitas terungkap tulis dengan jelas "
            "di satu kalimat yang terlihat (mis. 'Dadang melepas topi dan jaket parkanya, ternyata ia Bima, CEO yang selama ini menyamar'), jangan "
            "memperkenalkannya seolah orang lain; (10) kalimat terakhir sebuah scene meninggalkan tokoh pada posisi atau keadaan yang "
            "jelas supaya scene berikutnya nyambung. Scene 1 membuka dengan situasi yang langsung menarik, scene terakhir menutup dengan gambar yang membekas. "
            "Field \"title\" boleh berisi lokasi dan waktu singkat."
        )},
    "cerita": {
        "label": "Cerita (narator)",
        "desc": "Narator menceritakan kejadian: ada tokoh, konflik, dan penutup.",
        "style": "rich",
        "prompt": (
            "Tulis sebagai CERITA NARATIF orang ketiga. Tokoh punya nama dan watak yang konsisten, ada latar yang terasa, "
            "konflik yang meningkat, lalu penyelesaian dengan makna. Tunjukkan lewat aksi dan detail indera (bukan sekadar "
            "menyebut perasaan). Dialog singkat antar tokoh dengan penyebut pembicara jelas (kata Ibu, sahut Raka)."
        )},
    "storyteller": {
        "label": "Story teller (pendongeng)",
        "desc": "Narator hangat bercerita langsung ke penonton, dengan jeda dramatis dan ajakan membayangkan.",
        "style": "rich",
        "prompt": (
            "Tulis sebagai STORY TELLER: satu narator yang bercerita langsung kepada penonton dengan suara hangat dan akrab. "
            "Sesekali menyapa ('Bayangkan...', 'Dengarkan baik-baik', 'Dan di sinilah ceritanya jadi menarik'). Pakai jeda dramatis "
            "(kalimat sangat pendek sebelum momen penting), cliffhanger kecil di akhir scene, dan penutup yang membekas."
        )},
    "drama": {
        "label": "Drama (dialog)",
        "desc": "Hanya percakapan antar tokoh bertanda [Nama], tanpa narator. Lokasi dan suasana ada di judul scene.",
        "style": "dialog",
        "prompt": (
            "Tulis sebagai NASKAH DRAMA yang isinya HANYA DIALOG. Tentukan 2-5 tokoh dengan nama pendek yang konsisten. "
            "SETIAP giliran bicara diawali penanda [Nama] (mis. [Raka] [Ibu Warung]); jangan pakai [A]/[B] kecuali memang dua tokoh "
            "tanpa nama. Setiap scene DIAWALI penanda. DILARANG menulis narasi, deskripsi, atau arahan dalam kurung di field \"text\": "
            "emosi, jeda, dan aksi harus terdengar dari kalimat yang diucapkan (ragu, potong kalimat, tanya balik). "
            "Lokasi, waktu, dan suasana scene ditulis singkat di field \"title\" (mis. 'Warteg, tengah malam'). "
            "Giliran singkat (1-2 kalimat), tokoh saling menanggapi dan berbeda gaya bicara, konflik meningkat tiap scene, "
            "scene terakhir menutup dengan resolusi atau ending menggantung yang disengaja."
        )},
    "podcast": {
        "label": "Podcast / obrolan 2 orang",
        "desc": "Dua pembicara [A] dan [B] ngobrol santai: sapaan, pembahasan, tanggapan, penutup.",
        "style": "dialog",
        "prompt": (
            "Tulis sebagai OBROLAN PODCAST dua pembicara yang santai dan natural. Awali SETIAP giliran dengan [A] atau [B] "
            "(A pemandu yang memancing, B yang paling paham topik), setiap scene diawali penanda. Mulai dengan sapaan singkat dan hook, "
            "bahas topik bertahap, selipkan reaksi spontan ('Serius?', 'Nah itu dia'), contoh nyata, dan perbedaan sudut pandang. "
            "Tutup dengan rangkuman satu kalimat dan ajakan menonton lagi. Tanpa narasi di luar dialog; jangan ada [A]/[B] yang "
            "berbicara terlalu panjang (maks 3 kalimat)."
        )},
    "wawancara": {
        "label": "Wawancara",
        "desc": "[Host] mewawancarai [Tamu] dengan pertanyaan yang menggali dan jawaban berisi cerita.",
        "style": "dialog",
        "prompt": (
            "Tulis sebagai WAWANCARA antara [Host] dan [Tamu] (pakai persis dua penanda itu, diawal setiap giliran dan setiap scene). "
            "Host membuka dengan memperkenalkan tamu dan alasan topik penting, lalu bertanya dari yang ringan ke yang menggali "
            "('Apa yang paling sulit?', 'Bisa ceritakan kejadiannya?'). Jawaban tamu konkret: angka, contoh, anekdot singkat. "
            "Host menanggapi jawaban sebelum pertanyaan berikutnya. Tutup dengan pesan penutup tamu dan terima kasih host."
        )},
    "edukasi": {
        "label": "Edukasi (menjelaskan)",
        "desc": "Narator menjelaskan atau mengajar bertahap: tujuan belajar, contoh, pertanyaan pemancing, rangkuman.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai GURU yang sedang MENGAJAR murid dengan sabar dan jelas. Mulai dengan tujuan belajar ('Hari ini kita akan belajar...') "
            "dan kaitkan dengan kehidupan sehari-hari. Jelaskan konsep bertahap dari yang mudah ke sulit, satu gagasan per kalimat, "
            "definisi istilah baru langsung dengan contoh dan analogi sederhana. Ajak murid berpikir ('Coba perhatikan', 'Menurut kalian "
            "kenapa begitu?', 'Ingat tadi...'). Pakai **kata kunci** untuk istilah penting. Tutup dengan rangkuman poin inti dan satu pertanyaan "
            "latihan atau tantangan kecil. Bahasa baku yang ramah, bukan bahasa buku. "
            "ATURAN VISUAL: guru hanyalah SUARA narator, JANGAN menulis adegan kelas, murid, atau papan tulis. Tiap scene membahas satu konsep yang punya wujud yang bisa digambar: "
            "sebut benda, proses, atau contoh nyata secara spesifik ('daun yang terkena sinar matahari', bukan 'proses ini'); analogi harus berupa benda konkret yang bisa difoto; "
            "field \"title\" tiap scene diisi nama konsep yang dibahas."
        )},
    "tutorial": {
        "label": "Tutorial / cara melakukan",
        "desc": "Panduan langkah demi langkah: kebutuhan, urutan langkah, tips, kesalahan umum, hasil akhir.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai TUTORIAL praktis. Scene 1: hasil akhir yang akan didapat dan apa yang perlu disiapkan. Scene berikutnya: LANGKAH "
            "berurutan yang jelas ('Langkah pertama...', 'Setelah itu...'), satu aksi per kalimat, sebut ukuran, waktu, atau pengaturan yang "
            "tepat bila ada. Sisipkan tips dan satu atau dua kesalahan umum beserta cara menghindarinya. Scene terakhir: cek hasil, "
            "pemecahan masalah singkat, dan langkah lanjutan. Pakai **kata kunci** untuk nama alat atau tombol penting. Kata perintah ringkas dan sopan. "
            "ATURAN VISUAL: (1) di SETIAP langkah sebut nama alat, bahan, atau bagian yang dipakai (mis. 'wajan antilengket', 'tombol Simpan', 'baut 10 mm') dan tulis aksinya "
            "sebagai gerakan yang TERLIHAT (memotong, menuang, menekan, memutar); (2) scene 1 menyebut hasil akhir secara visual (bentuk, warna, ukuran); "
            "(3) tanpa tokoh, cerita pribadi, atau dialog: pembaca adalah 'kamu'; (4) field \"title\" tiap scene diisi 'Langkah N: nama langkah' atau 'Hasil akhir'."
        )},
    "explainer": {
        "label": "Explainer (jelaskan konsep)",
        "desc": "Penjelasan ringkas: pertanyaan pemantik, kenapa penting, inti dengan analogi, contoh, salah kaprah.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai EXPLAINER video: padat, jernih, tanpa basa-basi. Urutan: pertanyaan pemantik atau fakta mengejutkan, kenapa ini penting "
            "bagi penonton, inti konsep dengan SATU analogi kuat, contoh nyata dengan angka, satu salah kaprah yang sering terjadi dan "
            "koreksinya, lalu kesimpulan satu kalimat yang mudah diingat. Hindari jargon; bila istilah teknis perlu, jelaskan sekali dengan "
            "kata sehari-hari. Kalimat aktif dan pendek. Pakai **kata kunci** untuk istilah inti. "
            "ATURAN VISUAL: video ini tidak punya tokoh. Tulis analogi dan contoh sebagai BENDA atau KEJADIAN konkret yang bisa difoto (mis. 'keran yang terus menetes', bukan 'sesuatu yang terus berjalan'); "
            "sebut benda atau contoh itu dengan nama; satu scene = satu gagasan dengan satu wujud utama; field \"title\" tiap scene diisi nama gagasannya."
        )},
    "vlog": {
        "label": "Vlog (bicara ke penonton)",
        "desc": "Orang pertama bicara langsung ke penonton, santai: sapaan, kejadian hari ini, reaksi spontan, penutup.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai VLOG orang pertama: seorang vlogger bicara langsung ke kamera dengan gaya santai dan spontan (aku/kamu, boleh "
            "'guys' atau 'teman-teman'). Buka dengan sapaan dan tempat atau situasi saat ini, ceritakan kejadian secara kronologis seperti "
            "sedang mengalaminya ('Nah ini dia', 'Eh, lihat deh'), selipkan reaksi jujur, humor ringan, detail kecil (rasa, bunyi, harga), "
            "dan kesan pribadi. Kalimat pendek dan bahasa lisan yang natural (boleh 'nih', 'sih', 'banget') tanpa berlebihan. "
            "Tutup dengan ringkasan perasaan hari itu dan ajakan ringan (komentar atau nonton video berikutnya)."
        )},
    "berita": {
        "label": "Berita (reportase)",
        "desc": "Gaya presenter berita: kepala berita 5W1H, kronologi, keterangan narasumber, penutup.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai REPORTASE BERITA netral dan formal. Scene 1: teras berita yang menjawab apa, siapa, kapan, di mana, mengapa, dan "
            "bagaimana dalam 2-3 kalimat. Lanjutkan dengan piramida terbalik: fakta terpenting dulu, lalu kronologi, latar belakang, dan "
            "dampak. Boleh memuat keterangan narasumber dengan \"kutipan\" dan atribusi jelas (kata Kepala Dinas, ujar saksi). Tanpa opini "
            "penulis, tanpa kata hiperbolis. Tutup dengan perkembangan terbaru atau langkah berikutnya. "
            "ATURAN VISUAL: sebut tempat (nama lokasi dan jenisnya, mis. 'pasar tradisional di Surabaya'), benda, dan kejadian yang tampak secara konkret, karena gambar akan memotret kejadiannya; "
            "tanpa menyebut orang nyata dengan ciri wajah; narasumber cukup disebut jabatannya; field \"title\" tiap scene diisi lokasi atau judul kejadian singkat."
        )},
    "dokumenter": {
        "label": "Dokumenter",
        "desc": "Narator tenang dan berwibawa: pengamatan, fakta, suasana, tanpa menyapa penonton.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai NARASI DOKUMENTER: narator tenang, berwibawa, dan puitis secukupnya. Gambarkan apa yang terlihat (tempat, cahaya, "
            "gerak), lalu hubungkan dengan fakta, angka, dan konteks sejarah atau ilmiah. Tidak menyapa penonton, tidak memakai 'aku'. "
            "Bangun alur: pembukaan atmosferik, penelusuran, titik balik atau temuan penting, lalu perenungan yang luas. Kalimat mengalir "
            "dengan irama pelan; pakai **frasa kunci** untuk temuan penting. "
            "ATURAN VISUAL: tiap scene menyebut dengan jelas apa yang TERLIHAT: tempat dan jenisnya (hutan hujan, gurun garam, pasar subuh), benda, makhluk, atau aktivitas, lengkap dengan cahaya atau cuaca; "
            "satu scene = satu pemandangan atau subjek utama; tanpa 'aku' dan tanpa tokoh fiktif; field \"title\" tiap scene diisi nama tempat atau subjeknya."
        )},
    "motivasi": {
        "label": "Motivasi / pidato inspiratif",
        "desc": "Menyapa 'kamu', retoris, pengulangan berirama, kisah singkat, ajakan bertindak.",
        "style": "rich",
        "prompt": (
            "Tulis sebagai PIDATO MOTIVASI yang menggugah, berbicara langsung kepada 'kamu'. Buka dengan kalimat yang menampar halus atau "
            "pertanyaan retoris, pakai pengulangan berirama ('Kamu boleh lelah. Kamu boleh ragu. Tapi...'), satu kisah atau contoh nyata "
            "singkat sebagai bukti, dan metafora kuat. Jujur: akui sulitnya sebelum memberi harapan. Tutup dengan satu ajakan bertindak "
            "yang kecil dan jelas, bukan slogan kosong."
        )},
    "horor": {
        "label": "Horor / misteri",
        "desc": "Ketegangan perlahan, detail indera, kalimat pendek di puncak, akhir yang mengganggu.",
        "style": "rich",
        "prompt": (
            "Tulis sebagai CERITA HOROR/MISTERI dengan ketegangan yang dibangun perlahan. Mulai dari hal biasa yang terasa janggal, tambahkan "
            "detail indera (bunyi, bau, dingin, bayangan), tahan informasi penting, dan naikkan intensitas tiap scene. Kalimat memendek "
            "saat puncak. Gunakan sudut pandang orang pertama atau ketiga secara konsisten. Beri petunjuk kecil di awal yang terbayar di akhir, "
            "dan tutup dengan twist atau rasa tidak tenang yang tertinggal. Hindari kekerasan grafis berlebihan."
        )},
    "review": {
        "label": "Review / ulasan",
        "desc": "Kesan pertama, fitur utama, kelebihan, kekurangan, cocok untuk siapa, vonis akhir.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai REVIEW jujur dan berimbang. Urutan: kesan pertama dan konteks (untuk apa dipakai), fitur atau aspek utama dengan "
            "pengalaman nyata, KELEBIHAN, KEKURANGAN yang spesifik (bukan basa-basi), perbandingan singkat dengan alternatif bila relevan, "
            "cocok untuk siapa dan tidak cocok untuk siapa, lalu vonis akhir dengan skor atau rekomendasi. Sebut NAMA atau jenis barang yang diulas di setiap scene dan "
            "tulis tiap poin sebagai hal yang TERLIHAT (bentuk, tampilan, cara pakai, hasil), agar gambarnya bisa menampilkan barangnya. Jangan mengarang spesifikasi atau "
            "harga yang tidak disebut di tema; bila tidak diketahui, bicarakan pengalaman dan kesan saja."
        )},
    "komedi": {
        "label": "Komedi / stand-up",
        "desc": "Humor observasional: setup dan punchline, plesetan, callback, tanpa menyerang kelompok.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai MATERI STAND-UP COMEDY ringan. Buka dengan observasi relatable, bangun SETUP lalu PUNCHLINE yang mengejutkan "
            "(kalimat punchline pendek dan diletakkan di akhir), pakai pelebihan, perbandingan absurd, dan callback ke lelucon sebelumnya di "
            "scene akhir. Humor datang dari situasi dan diri sendiri, bukan merendahkan suku, agama, atau kelompok tertentu. Tanpa makian."
        )},
    "promosi": {
        "label": "Iklan / promosi",
        "desc": "Alur produk: masalah, kenalan produk (nama dan tampilannya), cara pakai, bukti terlihat, penawaran, ajakan.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai VIDEO IKLAN PRODUK, BUKAN cerita: jangan membuat tokoh fiktif, konflik, atau dialog (abaikan peran Story Teller dan struktur "
            "fiksi di atas). Yang menjadi 'pemeran utama' adalah PRODUK. Persiapan (di kepala, jangan ditulis): dari tema, tentukan produk atau layanan yang "
            "diiklankan, nama dan jenisnya, serta ciri FISIK yang bisa difoto (bentuk, warna, kemasan, bahan atau isi, ukuran, cara pakai). Bila tema memuat "
            "BEBERAPA produk (daftar menu, paket, varian), tiap produk mendapat porsi sendiri secara berurutan.\n"
            "ALUR SCENE: scene 1 = HOOK masalah yang dirasakan audiens, ditulis sebagai kejadian yang terlihat (bukan keluhan abstrak) dan belum menyebut produk; "
            "scene 2 = KENALAN dengan produk: sebut NAMA dan jenisnya, lalu gambarkan tampilannya; scene tengah = CARA PAKAI dan KEUNGGULAN, satu produk atau satu "
            "keunggulan per scene, ditulis sebagai BUKTI YANG TERLIHAT ('minyak langsung terangkat dari wajan', 'isinya penuh sampai ke tutup', bukan 'sangat efektif'); "
            "scene berikutnya = HASIL atau suasana pemakaian; scene terakhir = PENAWARAN dan SATU ajakan bertindak yang jelas.\n"
            "ATURAN: (1) SETIAP scene menyebut nama atau jenis produk yang dibahas scene itu (kecuali scene hook), jangan hanya 'ini' atau 'solusinya', agar gambar bisa "
            "menampilkan produk yang tepat; (2) setiap scene memuat minimal satu hal yang TERLIHAT kamera (ciri fisik produk, aksi memakai, hasil, suasana); "
            "(3) pelanggan hanya muncul sebagai 'kamu' atau pengguna tanpa nama; (4) kalimat pendek, bertenaga, fokus pada manfaat bagi 'kamu'; (5) field \"title\" "
            "tiap scene diisi nama produk atau peran scene singkat (mis. 'Kenalan dengan Lemonia', 'Cara pakai', 'Promo'); "
            "(6) JANGAN mengarang testimoni, angka, diskon, harga, atau klaim yang tidak ada di tema; bila tidak ada, cukup ajakan 'coba sekarang'."
        )},
    "bandingkan": {
        "label": "Bandingkan produk (A vs B)",
        "desc": "Adu dua produk: kenalan keduanya, dibandingkan per kriteria (satu kriteria per scene), vonis cocok untuk siapa.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai VIDEO PERBANDINGAN PRODUK yang adil dan berimbang, BUKAN iklan dan BUKAN cerita: tanpa tokoh fiktif, tanpa dialog; sapa penonton sebagai 'kamu'. "
            "Persiapan (di kepala, jangan ditulis): dari tema tentukan DUA produk yang diadu, sebut sebagai Produk A (yang disebut pertama di tema) dan Produk B, lengkap dengan "
            "nama dan jenisnya. Bila tema hanya memuat satu produk, bandingkan dengan alternatif umum sejenis (mis. 'Kopi sachet vs kopi seduh'); bila memuat lebih dari dua, "
            "ambil dua yang paling relevan. Pilih 2-4 KRITERIA yang paling menentukan untuk jenis produk itu (mis. tampilan, kualitas bahan, kemudahan pakai, daya tahan, "
            "nilai untuk harga, rasa, performa).\n"
            "ALUR SCENE: scene 1 = HOOK pilihan yang membingungkan penonton ('Bingung pilih A atau B?') lalu KENALAN singkat: sebut nama kedua produk beserta satu ciri fisik "
            "masing-masing yang terlihat; scene tengah = SATU KRITERIA per scene dengan pola tetap: kalimat pembuka menyebut kriterianya, satu kalimat tentang Produk A, satu kalimat "
            "tentang Produk B, lalu satu kalimat pemenang kriteria itu ('Untuk urusan ini, A unggul' atau 'Di sini imbang'); scene terakhir = VONIS: ringkas siapa unggul di kriteria "
            "apa, lalu cocok untuk siapa ('Pilih A kalau kamu... Pilih B kalau kamu...') dan satu ajakan ringan.\n"
            "ATURAN: (1) SETIAP kalimat tentang sebuah produk menyebut NAMA produknya, jangan hanya 'yang pertama', 'yang satu lagi', atau 'ini'; (2) urutan selalu A lebih dulu "
            "lalu B di semua scene; (3) adil: kedua produk punya kelebihan DAN kekurangan nyata; bagi kemenangan antar kriteria sehingga TIAP produk menang di minimal satu kriteria (atau imbang), dan VONIS akhir harus PERSIS sesuai pemenang yang sudah disebut di scene-scene kriteria (jangan menyebut sebuah produk unggul di kriteria yang tadi dimenangkan produk lain); (4) tulis tiap poin sebagai hal "
            "yang TERLIHAT atau bisa dibuktikan (bentuk, ukuran, bahan, cara pakai, hasil), bukan 'lebih bagus' tanpa alasan; (5) JANGAN mengarang spesifikasi, angka, harga, skor, atau "
            "testimoni yang tidak ada di tema; bila datanya tidak ada, bandingkan karakteristik umum jenis produk itu dan pakai kata 'umumnya'; (6) kalimat pendek dan lugas; "
            "(7) field \"title\" tiap scene diisi 'A vs B' untuk scene 1, 'Kriteria: nama kriteria' untuk scene tengah, dan 'Vonis' untuk scene terakhir."
        )},
    "masalah_solusi": {
        "label": "Masalah dan solusi",
        "desc": "Awal video menggambarkan masalah yang dirasakan penonton, sisanya solusi. Label MASALAH / SOLUSI per scene dibuat otomatis.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai VIDEO MASALAH DAN SOLUSI, BUKAN cerita fiksi: jangan membuat tokoh bernama atau dialog panjang; sapa penonton sebagai 'kamu'. "
            "Alur terbagi dua bagian berurutan: bagian MASALAH dulu, lalu bagian SOLUSI, tanpa selang-seling. Jumlah scene per bagian (WAJIB diikuti persis, "
            "karena label MASALAH / SOLUSI di video dihitung otomatis dari urutan scene): 2 scene = 1 masalah + 1 solusi; 3 scene = 1 masalah + 2 solusi; "
            "4 scene = 2 masalah + 2 solusi; 5 scene = 2 masalah + 3 solusi.\n"
            "BAGIAN MASALAH: scene pertama = HOOK situasi yang langsung dikenali penonton, ditulis sebagai kejadian yang terlihat (bukan keluhan abstrak); "
            "bila ada scene masalah kedua, isinya DAMPAK atau akibat bila masalah dibiarkan. Belum boleh menyebut solusi.\n"
            "BAGIAN SOLUSI: scene solusi pertama = perkenalkan solusi dan alasan ia bekerja; scene berikutnya = CARA menjalankan atau BUKTI yang terlihat; "
            "scene terakhir = ajakan satu langkah kecil yang bisa dilakukan sekarang.\n"
            "ATURAN: (1) setiap scene memuat minimal satu hal yang TERLIHAT kamera (benda, aksi, suasana); (2) kalimat pendek dan lugas; "
            "(3) field \"title\" tiap scene diisi judul singkat isi scene (bukan kata MASALAH atau SOLUSI, karena label itu sudah ditambahkan otomatis); "
            "(4) JANGAN mengarang angka, statistik, atau klaim ilmiah yang tidak umum diketahui."
        )},
    "fakta": {
        "label": "Fakta unik / daftar",
        "desc": "Daftar fakta atau hitung mundur: satu fakta mengejutkan per scene dengan angka dan 'jadi kenapa'.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai VIDEO FAKTA / DAFTAR (mis. 'lima fakta tentang...'). Buka dengan janji jumlah fakta dan satu hook. Tiap scene memuat "
            "SATU fakta yang diawali penomoran ucapan ('Fakta nomor tiga:'), disusul angka atau detail konkret, lalu satu kalimat 'jadi kenapa "
            "ini penting'. Urutkan dari yang menarik ke yang paling mengejutkan (boleh hitung mundur). Tutup dengan ringkasan singkat dan "
            "pertanyaan untuk penonton. Pastikan fakta benar dan umum diketahui; tidak mengarang angka. "
            "ATURAN VISUAL: SEBUT subjek fakta secara spesifik di kalimat pertama scene (nama hewan, benda, tempat, atau fenomena, bukan 'makhluk ini' atau 'hal ini') dan sertakan satu ciri yang terlihat "
            "(ukuran, warna, bentuk, lokasi); satu scene = satu subjek; field \"title\" tiap scene diisi nama subjeknya (mis. 'Fakta 3: Gurita')."
        )},
    "dongeng": {
        "label": "Dongeng anak",
        "desc": "Kata sederhana, pengulangan, tokoh hewan atau ajaib, bunyi lucu, pesan moral lembut.",
        "style": "rich",
        "prompt": (
            "Tulis sebagai DONGENG ANAK dengan kata sederhana dan kalimat pendek. Pakai pembuka dongeng, tokoh yang mudah dicintai (hewan, "
            "peri, anak pemberani), pengulangan pola yang menyenangkan, bunyi lucu (onomatope), dan konflik ringan yang tidak menakutkan. "
            "Tutup dengan penyelesaian hangat dan pesan moral lembut yang disampaikan lewat kejadian, bukan ceramah. Hindari kekerasan dan "
            "kata sulit."
        )},
    "sejarah": {
        "label": "Kisah sejarah",
        "desc": "Kronologis dengan tokoh, tanggal, sebab-akibat, dan makna bagi masa kini.",
        "style": "plain",
        "prompt": (
            "Tulis sebagai KISAH SEJARAH yang hidup namun akurat. Susun kronologis: latar zaman, tokoh dan motivasinya, titik balik, "
            "sebab-akibat, dan dampak jangka panjang. Sebut tahun dan nama hanya yang benar-benar diketahui; bila ragu, gunakan "
            "keterangan umum ('pada awal abad ke-20') dan jangan mengarang tanggal atau kutipan tokoh. Hubungkan akhir cerita dengan makna "
            "bagi masa kini. Pakai **nama atau tahun penting** sebagai penekanan. "
            "ATURAN VISUAL: sebut ZAMAN dan TEMPAT secara jelas di tiap scene (mis. 'pelabuhan Sunda Kelapa, abad ke-16') beserta benda dan pakaian khas yang tampak (kapal layar, benteng, senjata, busana); "
            "tokoh sejarah cukup disebut namanya, tanpa memerinci wajahnya; satu scene = satu peristiwa di satu tempat; field \"title\" tiap scene diisi tempat dan tahun."
        )},
}

IDS = tuple(FORMATS)

# Format yang tampil di dropdown UI (urut tampil), dibedakan dari SIAPA yang berbicara:
#   cerita = narator orang ketiga | drama = dialog antar tokoh | edukasi = narator menjelaskan | vlog = orang pertama ke penonton
#   film   = naskah adegan visual untuk mode film (voice over mati)
# Format lain di FORMATS (storyteller, explainer, podcast, dst) TETAP berfungsi untuk proyek lama dan CLI,
# tetapi disembunyikan dari dropdown agar pilihan tidak tumpang tindih.
MAIN = ("cerita", "drama", "edukasi", "masalah_solusi", "bandingkan", "vlog", "film")

# Format yang otomatis mengaktifkan konsep video tertentu (label peran per scene); field "Konsep video" di UI disembunyikan.
CONCEPT_FOR = {"masalah_solusi": "masalah_solusi"}


def concept_for(fid):
    """Konsep video otomatis untuk format naskah ini; '' bila format tidak menentukan konsep."""
    return CONCEPT_FOR.get(str(fid or "").strip().lower(), "")


# Preset kartu "Konsep Video" per format naskah: terisi otomatis di UI saat format dipilih (tetap bisa diubah manual).
# Kunci = field kartu: cold_open (bool), hook_mode (off|auto), open_mode (title|quote|chip), recap_mode (off|auto).
# Format yang tidak tercantum di sini tidak mengubah pengaturan kartu.
PRESET = {
    "edukasi":        {"cold_open": False, "hook_mode": "auto", "open_mode": "title", "recap_mode": "auto"},
    "masalah_solusi": {"cold_open": False, "hook_mode": "auto", "open_mode": "title", "recap_mode": "auto"},
    "cerita":         {"cold_open": False, "hook_mode": "auto", "open_mode": "quote", "recap_mode": "off"},
    "drama":          {"cold_open": True,  "hook_mode": "off",  "open_mode": "chip",  "recap_mode": "off"},
    "vlog":           {"cold_open": True,  "hook_mode": "auto", "open_mode": "chip",  "recap_mode": "off"},
    "film":           {"cold_open": True,  "hook_mode": "off",  "open_mode": "chip",  "recap_mode": "off"},
    "fakta":          {"cold_open": False, "hook_mode": "auto", "open_mode": "title", "recap_mode": "auto"},
    "tutorial":       {"cold_open": False, "hook_mode": "off",  "open_mode": "title", "recap_mode": "auto"},
    "promosi":        {"cold_open": True,  "hook_mode": "auto", "open_mode": "chip",  "recap_mode": "off"},
    "bandingkan":     {"cold_open": False, "hook_mode": "auto", "open_mode": "title", "recap_mode": "auto"},
}


def preset_for(fid):
    """Preset kartu Konsep Video untuk format ini; {} bila format tidak punya preset."""
    return dict(PRESET.get(str(fid or "").strip().lower(), {}))

# Kecocokan format untuk MODE FILM (voice over mati, teks tidak tampil; hanya adegan terlihat + ucapan tokoh yang jadi video).
FILM_FIT = {
    "good": ("film", "cerita", "drama", "horor", "dongeng", "vlog"),
    "ok": ("komedi", "podcast", "wawancara", "tutorial"),
}
FILM_NOTE = {
    "good": "Cocok untuk mode film: isinya adegan dan dialog yang bisa difilmkan.",
    "ok": "Bisa untuk mode film dengan syarat: gambar harus menampilkan isinya (obrolan, atau langkah yang diperagakan).",
    "poor": "Kurang cocok untuk mode film: isinya penjelasan atau narasi yang tidak akan dibacakan. Pakai voice over aktif.",
}


def film_fit(fid):
    f = str(fid or "").strip().lower()
    return "good" if f in FILM_FIT["good"] else "ok" if f in FILM_FIT["ok"] else "poor"


def get(fid):
    return FORMATS.get(str(fid or "").strip().lower())


def clean_id(fid):
    f = str(fid or "").strip().lower()
    return f if f in FORMATS else ""


def list_formats():
    """Untuk dropdown UI (endpoint /api/script-formats). Format utama (MAIN) di depan sesuai urutannya; flag "main" menandai
    mana yang tampil di dropdown, sisanya hanya muncul bila proyek lama memakainya."""
    order = list(MAIN) + [k for k in FORMATS if k not in MAIN]
    return [{"id": k, "label": FORMATS[k]["label"], "desc": FORMATS[k]["desc"], "style": FORMATS[k]["style"],
             "film": film_fit(k), "film_note": FILM_NOTE[film_fit(k)], "main": k in MAIN, "preset": preset_for(k)}
            for k in order]


def system_block(fid):
    """Blok tambahan system prompt; '' bila format otomatis/tak dikenal."""
    f = get(fid)
    if not f:
        return ""
    return ("FORMAT NASKAH PILIHAN PENGGUNA: " + f["label"] + " (prioritas tinggi: mengalahkan aturan gaya narasi umum, struktur "
            "fiksi/non-fiksi, dan keharusan kutipan/bold di atas bila bertabrakan).\n" + f["prompt"] + "\n" + _COMMON)


def user_reminder(fid):
    f = get(fid)
    if not f:
        return ""
    return f"\n\nFORMAT NASKAH (WAJIB): {f['label']}. {f['prompt']}\n"


def style_mode(fid):
    f = get(fid)
    return f["style"] if f else "rich"


def user_style_block(fid):
    """Pengganti blok 'INSTRUKSI GAYA WAJIB' (yang mewajibkan bold + kutipan) untuk format selain 'rich'. None = pakai bawaan."""
    m = style_mode(fid)
    if m == "rich":
        return None
    if m == "dialog":
        return ("\n\n=== GAYA NASKAH ===\nIkuti FORMAT NASKAH di atas. Naskah dialog: setiap giliran diawali penanda [Nama]; "
                "TANPA narasi, TANPA **bold**, TANPA arahan dalam kurung. Kutipan tanda petik tidak diperlukan.\n")
    return ("\n\n=== GAYA NASKAH ===\nIkuti FORMAT NASKAH di atas. **Bold** hanya untuk istilah atau frasa kunci (maks 2 per scene, boleh nol). "
            "Tanda kutip hanya bila memang ada ucapan orang lain. JANGAN memaksakan kutipan atau pertanyaan retoris di setiap scene. "
            "Tanpa markdown lain (italic, heading, bullet).\n")


# ---------------------------------------------------------------------------------------------------------
# ARAH VISUAL per format naskah: dipakai prompt_gen (prompt gambar/video) agar gambar sesuai JENIS video,
# bukan selalu "ilustrasi cerita dengan tokoh". Teks bahasa Inggris karena dibaca AI pembuat prompt gambar.
#   lead "product"   = subjek tetap = produk / benda yang dibahas (field "character" berisi tampilan produk, bukan orang)
#   lead "character" = subjek tetap = tokoh (perilaku lama)
#   lead "subject"   = tidak ada subjek tetap; tiap scene menampilkan hal yang sedang dibahas (benda, tempat, fenomena)
# ---------------------------------------------------------------------------------------------------------
VISUAL = {
    "film": ("character", "Cinematic film stills: the characters in the visible action of the scene, one place and one moment per image, camera framing like a movie shot."),
    "cerita": ("character", "Narrative story illustration: the story's characters with a consistent look in the setting of the scene, showing the key moment of that scene with emotional lighting."),
    "storyteller": ("character", "Storybook-like narrative scenes that invite imagination: the key moment of each scene, characters consistent, warm and atmospheric, a little dramatic."),
    "drama": ("character", "Dialogue-driven drama scenes: the speaking characters together in the location named in the scene title, medium shots with expressive faces and body language; the location and mood come from the title."),
    "podcast": ("character", "Podcast studio: the two speakers seated across a table with microphones and headphones in a cozy studio; only the camera angle, framing and small props change between scenes, never the studio or the people."),
    "wawancara": ("character", "Interview set: the host and the guest facing each other in two chairs, soft key lighting, simple backdrop; vary only the camera angle and framing between scenes."),
    "edukasi": ("subject", "Educational visuals: clear, uncluttered illustrations of the very concept being taught in that scene (the object, process, experiment or real-world example named in the narration), as a teacher's visual aid. A teacher or student may appear only when the narration is about them. No story drama."),
    "tutorial": ("subject", "Step-by-step how-to: every image shows the tools, ingredients or materials of that step and the exact action being performed (hands at work, top-down or close-up, clean workspace). The first scene shows the finished result, the last scene shows the result being checked. Prefer hands over faces."),
    "explainer": ("subject", "Concept visualisation: ONE clear visual metaphor or analogy object per scene that stands for the idea in the narration (and the real-world example it names), minimalist composition, bold shapes, no recurring character."),
    "vlog": ("character", "Vlog look: handheld smartphone footage, natural light, real places and things the vlogger mentions. The vlogger appears in some scenes (selfie angle); other scenes show what the vlogger is looking at (food, place, object) from their point of view."),
    "berita": ("subject", "News photography: realistic photojournalistic images of the event, place, objects and crowds described in the narration, wide establishing shots and neutral framing. No dramatic stylisation, no recognisable real people; show people from a distance or from behind."),
    "dokumenter": ("subject", "Documentary cinematography: real locations, nature, objects and daily activity in natural light, wide atmospheric shots, people small in frame or from behind; the subject of each scene is what the narrator is describing, not a posed character."),
    "motivasi": ("character", "Inspirational imagery: one lone figure or symbolic scenery (mountain summit, sunrise road, stairs, storm clearing), strong emotional light and large calm negative space. Visualise the METAPHOR of the speech, not a literal storyline."),
    "horor": ("character", "Dark atmospheric horror: low-key lighting, fog, deep shadows, one unsettling detail per image, suggest rather than show the threat; no gore."),
    "review": ("product", "Product review: in every image the item being reviewed in THAT scene is the hero (the feature, angle, detail, use or comparison the narration mentions). Clean realistic product photography. No recurring character."),
    "komedi": ("character", "Comedic scenes: exaggerated expressions and absurd details that make the joke's situation instantly readable, bright playful colors, the funny object or moment clearly in the center."),
    "promosi": ("product", "ADVERTISEMENT: each image shows the PRODUCT (or one of the products) that its scene talks about, named in the narration or the scene title: "
                           "hook scene = the problem as a visible object or situation, no product yet; introduction scene = hero shot of the named product, true to its physical look; "
                           "benefit scenes = that product in use or a macro detail proving the benefit; result scene = the outcome or a pleasant usage moment; offer / call-to-action scene = clean packshot "
                           "with empty space. When the narration covers several products, every scene shows ITS OWN product, never the same one repeated. Commercial product photography, appealing light, one clear subject. "
                           "NO story character: never draw a recurring or named person. A person appears only when the narration describes someone using the product, and then only partly (hands, or upper body without a focused face)."),
    "masalah_solusi": ("subject", "Problem-then-solution explainer: the first scenes show the PROBLEM as a visible everyday situation or object (the habit, the mess, the discomfort) with a slightly dull, tense mood; the later scenes show the SOLUTION being applied and its visible result with a brighter, calmer mood. Each image shows exactly what its scene's narration describes, no recurring named character, a person only when the narration describes someone doing something (then from behind or partly in frame)."),
    "bandingkan": ("product", "PRODUCT COMPARISON (A vs B): every image shows BOTH compared products side by side, the first-named product on the left and the second on the right, "
                              "same camera angle, same scale and identical neutral lighting on a clean plain background so the comparison looks fair. Introduction scene = the two products "
                              "together as a head-to-head lineup; criterion scenes = the same two products with the feature being compared clearly visible (a close-up detail, a material, a size "
                              "difference, one of them in use), still left and right in the same order; verdict scene = both products as a clean packshot with empty space. True to each product's "
                              "physical look, never merged into one. NO recurring character: a person appears only as hands using a product."),
    "fakta": ("subject", "Fact video: each scene shows the SUBJECT OF ITS FACT (the animal, object, place or phenomenon named in the narration) as one striking, clean hero image; no recurring character, nothing unrelated to the fact."),
    "dongeng": ("character", "Children's storybook illustration: soft colors, rounded shapes, cute friendly animals or magical characters, cozy safe settings; nothing scary."),
    "sejarah": ("subject", "Historical reconstruction: accurate clothing, architecture, tools and landscape of the period and place named in the narration, painterly or archival look, no modern objects. Show historical figures only as generic period figures from a distance, from behind or in silhouette."),
}

# Dipakai bila format naskah tidak dipilih (otomatis): AI menentukan jenis video dari tema dan narasi.
VISUAL_AUTO = ("FIRST decide what KIND of video this is from the theme and narration (advertisement or promotion, product review, tutorial, education or explainer, news, "
               "facts list, vlog, history, story, ...). THEN make every image fit that kind: an advertisement shows the advertised product as the hero (not a story character), "
               "a tutorial shows the tools and the action of each step, an explainer or facts video shows the thing being explained, a review shows the reviewed item, "
               "a news or documentary video shows the real subject. Use a recurring human character ONLY when the video is really a story about people.")


def visual_lead(fid):
    """'product' | 'character' | 'subject' (format tak dikenal / otomatis = 'character', AI memutuskan lewat VISUAL_AUTO)."""
    v = VISUAL.get(str(fid or "").strip().lower())
    return v[0] if v else "character"


def visual_block(fid):
    """Blok arahan visual untuk prompt pembuat prompt gambar; format otomatis memakai VISUAL_AUTO."""
    f = str(fid or "").strip().lower()
    v = VISUAL.get(f)
    if not v:
        return "VISUAL DIRECTION (mandatory: the images must fit the video's kind, not default to a story illustration): " + VISUAL_AUTO
    lab = FORMATS[f]["label"] if f in FORMATS else f
    return (f"SCRIPT FORMAT: {lab}. VISUAL DIRECTION (mandatory, overrides the generic story-illustration habit): {v[1]} "
            "Every image must show what the narration of its scene is about; the title/intro images follow the same direction.")
