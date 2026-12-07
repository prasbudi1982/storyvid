"""Katalog emoji untuk stiker video (storyvid/stickers.py).

Gambar emoji: Noto Emoji (Google, lisensi Apache 2.0) 128 px, disimpan di assets/emoji/<kode>.png.
  python -m storyvid.stickers fetch   -> unduh semua emoji katalog yang belum ada (butuh internet, sekali saja)

Format baris: kode unicode (hex, pisah "_" untuk rangkaian ZWJ) | nama pendek (dipakai AI / JSON) | kata kunci (Indonesia + Inggris).
Kata kunci dicocokkan di awal kata (mis. "tertawa" cocok dengan "tertawa-tawa").
"""

_RAW = """
1f600|grin|senang gembira tersenyum bahagia happy smile
1f602|laugh|tertawa lucu lawak konyol humor haha funny laugh
1f60d|love_eyes|suka kagum terpesona jatuh cinta idaman
1f60e|cool|keren santai percaya diri gaya cool
1f914|thinking|berpikir mikir ragu bimbang merenung pertanyaan think
1f62e|surprised|terkejut kaget heran takjub ternyata surprise
1f631|scream|ngeri takut histeris horor mengerikan seram shock
1f622|cry|sedih menangis tangis pilu sad
1f62d|sob|meraung menangis keras berduka terpukul sobbing
1f621|angry|marah emosi kesal murka geram angry
1f634|sleepy|tidur ngantuk lelah bosan lesu sleep
1f973|party_face|pesta rayakan ulang tahun selebrasi party
1f92f|mind_blown|luar biasa mengejutkan tak percaya mind
1f605|sweat_smile|lega gugup canggung keringat nyaris
1f644|eyeroll|jengkel malas muak sebal
1f62c|grimace|tegang canggung gelisah
1f970|hearts_face|sayang tersayang hangat terharu
1f60a|blush|bahagia malu senyum ramah
1f609|wink|kedip rahasia menggoda
1f61e|disappointed|kecewa murung patah semangat
1f630|anxious|cemas khawatir panik gelisah was-was
1f974|woozy|pusing mabuk bingung limbung
1f912|sick|sakit demam flu lemas
1f92e|vomit|mual muntah jijik
1f9d0|monocle|teliti selidik curiga periksa
1f928|raised_brow|curiga ragu mencurigakan janggal
1f975|hot_face|panas kepanasan gerah
1f976|cold_face|dingin beku kedinginan menggigil
1f47b|ghost|hantu setan arwah gentayangan roh
1f480|skull|tengkorak mati kematian jasad
2620|crossbones|bahaya racun maut berbahaya
1f47d|alien|alien makhluk asing luar angkasa
1f916|robot|robot otomatis kecerdasan buatan mesin
1f608|devil|iblis jahat nakal licik
1f383|pumpkin|labu halloween
1f9df|zombie|zombi mayat hidup
1f9db|vampire|vampir drakula penghisap
1f9d9|mage|penyihir sihir ajaib magic
1f44d|thumbs_up|bagus setuju benar oke baik suka mantap
1f44e|thumbs_down|buruk jelek tidak setuju gagal
1f44f|clap|tepuk tangan bravo selamat apresiasi
1f64f|pray|terima kasih doa mohon harap syukur
1f4aa|muscle|kuat tenaga semangat kekuatan perkasa tangguh
1f440|eyes|lihat perhatikan mata awasi mengintai tatapan
1f91d|handshake|kesepakatan sepakat kerja sama kolaborasi mitra
270c|victory|damai menang kemenangan
261d|point_up|satu pertama petunjuk perhatian
1f449|point_right|ini lihat arah tuju
1f44b|wave_hand|halo hai salam perpisahan sapa
1f64c|raised_hands|hore sukses merayakan berhasil
1f91e|fingers_crossed|semoga harapan beruntung
1f937|shrug|entah tidak tahu bingung
1f926|facepalm|menyesal konyol bodoh keliru
1f647|bow|hormat maaf menyesal tunduk
1f46a|family|keluarga orang tua anak
1f476|baby|bayi anak kecil lahir
1f9d3|elder|tua lansia kakek nenek sepuh
1f9d1_200d_1f4bb|technologist|programmer teknologi pekerja digital coding
1f9d1_200d_1f373|cook|koki masak juru
1f9d1_200d_1f3eb|teacher|guru dosen pengajar mengajar
1f9d1_200d_2695|doctor|dokter perawat medis tenaga kesehatan
1f575|detective|detektif penyelidik misteri penyidik
1f46e|police|polisi aparat petugas
1f9d1_200d_1f33e|farmer|petani pertanian sawah
1f9d1_200d_1f527|mechanic|teknisi montir bengkel
1f9d1_200d_1f4bc|office_worker|karyawan pegawai kantor pekerja
2757|exclamation|penting perhatian awas peringatan ingat
2753|question|pertanyaan bertanya apa mengapa kenapa bagaimana
1f4a1|bulb|ide gagasan inspirasi solusi cerdas terpikir
2b50|star|bintang favorit unggul terbaik
1f31f|glowing_star|istimewa luar biasa cemerlang bersinar
2728|sparkles|berkilau ajaib bersih baru kilau mempesona
1f525|fire|api panas viral tren populer membara kobaran
1f4a5|boom|ledakan tabrakan benturan dentuman
26a0|warning|bahaya peringatan hati-hati waspada risiko
1f6ab|prohibited|dilarang tidak boleh larangan terlarang
2705|check|benar selesai berhasil ceklis centang lolos
274c|cross|salah gagal batal tolak ditolak
2795|plus|tambah menambah plus bonus
27a1|arrow_right|lanjut menuju kemudian selanjutnya arah
2b06|arrow_up|naik meningkat atas
2b07|arrow_down|turun menurun bawah
1f504|cycle|ulang siklus putar berulang
1f4c8|chart_up|naik grafik pertumbuhan tren untung meningkat melonjak
1f4c9|chart_down|turun rugi anjlok krisis merosot menurun
1f4ca|bar_chart|statistik data grafik survei angka
1f4af|hundred|sempurna penuh seratus mutlak
1f3af|target|sasaran tujuan target fokus bidik
1f3c6|trophy|juara menang prestasi piala kemenangan
1f947|gold_medal|juara medali terbaik peringkat
1f514|bell|lonceng notifikasi pengumuman
23f0|alarm|alarm bangun pagi tenggat
231b|hourglass|waktu menunggu lama pasir
1f550|clock|jam pukul waktu detik menit
1f4c5|calendar|tanggal jadwal bulan hari kalender tahun
1f4a4|zzz|tidur mimpi lelap
1f4ac|speech|bicara percakapan pesan komentar obrolan
1f4ad|thought|pikiran bayangan lamunan membayangkan
2764|heart|cinta sayang kasih romantis peduli
1f494|broken_heart|patah hati putus kecewa kehilangan
1f48d|ring|cincin nikah lamaran pernikahan
1f381|gift|hadiah kado bingkisan
1f382|cake|kue ulang tahun
1f389|party|perayaan pesta konfeti meriah
1f388|balloon|balon
1f6a9|flag|bendera tanda titik penanda
1f451|crown|raja ratu mahkota puncak kuasa
1f48e|gem|permata berharga langka berlian
1f3b2|dice|peluang untung-untungan judi acak
1f9e9|puzzle|teka-teki bagian solusi potongan
267b|recycle|daur ulang lingkungan
1f517|link|tautan terhubung sambungan
1f4e2|loudspeaker|pengumuman umumkan seru
1f4e3|megaphone|promosi iklan teriak kampanye
1f3b5|music|musik lagu nada nyanyi
1f3ac|clapper|film sinema syuting
1f4f7|camera|foto kamera potret
1f4f9|video_camera|video rekam
1f3a4|microphone|mikrofon podcast bicara siaran
1f3a7|headphones|dengar audio mendengarkan
1f4fa|tv|televisi tv tayangan
1f4b0|money_bag|uang kekayaan kaya tabungan modal harta
1f4b5|dollar|dolar uang tunai
1f4b3|credit_card|kartu kredit bayar pembayaran utang
1f4b8|money_wings|boros uang melayang pengeluaran bocor
1f911|money_face|kaya serakah untung cuan
1f3e6|bank|bank tabungan kredit
1f6d2|cart|belanja keranjang beli
1f6cd|shopping_bags|tas belanja diskon promo
1f4e6|package|paket kiriman barang kardus
1f69a|truck|pengiriman kurir logistik angkut
1f9fe|receipt|struk nota tagihan faktur pajak
1f4bc|briefcase|kerja bisnis karier pekerjaan profesional
1f4cb|clipboard|daftar catatan dokumen checklist
1f4dd|memo|catatan menulis tugas tulisan
1f4c4|page|dokumen surat berkas halaman
1f4c1|folder|berkas arsip folder
1f4e7|email|surat elektronik email pesan
1f4de|telephone|telepon menelepon panggilan
1fa99|coin|koin receh uang logam
2696|scale|hukum adil timbangan keadilan pengadilan
1f3ed|factory|pabrik industri produksi
1f3e2|office_building|gedung kantor perusahaan korporasi
1f3ea|store|toko warung minimarket kios
1f3e0|house|rumah tempat tinggal hunian
1f3e5|hospital|rumah sakit klinik
1f3eb|school|sekolah kampus pendidikan
1f3db|government|pemerintah negara lembaga
1f4bb|laptop|komputer laptop kerja digital
1f4f1|phone|ponsel hp smartphone aplikasi gawai
1f5a5|desktop|komputer monitor desktop layar
2328|keyboard|papan ketik mengetik
1f512|lock|kunci aman terkunci privasi sandi keamanan
1f513|unlock|terbuka dibuka akses
1f511|key|kunci rahasia akses kunci-jawaban
1f310|globe|dunia internet web global jaringan
1f4e1|antenna|sinyal antena siaran satelit
1f50b|battery|baterai daya energi tenaga
1f50c|plug|listrik colokan kabel
1f9e0|brain|otak pikiran pintar kecerdasan cerdas akal
2699|gear|pengaturan mesin sistem roda gigi proses
1f527|wrench|perbaiki alat servis memperbaiki
1f6e0|tools|perkakas peralatan kerja alat
1f528|hammer|palu bangun membangun memukul
1f50d|magnifier|cari lihat teliti periksa selidik riset
1f4a3|bomb|bom ledak meledak
1f9ea|test_tube|percobaan eksperimen laboratorium kimia uji
1f52c|microscope|sains penelitian ilmiah mikroskop
1f9ec|dna|genetik dna keturunan gen
1f489|syringe|suntik vaksin imunisasi
1f48a|pill|obat pil terapi
1fa7a|stethoscope|periksa kesehatan dokter medis
1f9a0|microbe|kuman virus bakteri penyakit wabah
1f321|thermometer|suhu demam derajat temperatur
1f4d6|open_book|buku baca belajar kisah membaca
1f4da|books|buku pelajaran perpustakaan ilmu pengetahuan
1f393|graduation|wisuda sarjana lulus pendidikan gelar
270f|pencil|pensil menulis mencoret
1f5fa|map|peta wilayah rute
1f9ed|compass|arah navigasi kompas petunjuk
1f4cd|pin|lokasi tempat titik alamat
2600|sun|matahari cerah siang panas terik
1f319|crescent|bulan malam sabit
1f311|new_moon|gelap malam kelam gulita
1f315|full_moon|purnama bulan penuh
2601|cloud|awan mendung berawan
1f327|rain|hujan gerimis deras
26c8|storm|badai petir topan
26a1|lightning|petir listrik kilat cepat energi
2744|snowflake|salju dingin musim dingin
1f30a|ocean_wave|ombak laut air gelombang banjir
1f4a7|droplet|air tetes cairan keringat
1f308|rainbow|pelangi harapan warna
1f32a|tornado|puting beliung angin topan
1f30b|volcano|gunung berapi meletus lahar
1f30d|earth|bumi dunia planet
1f333|tree|pohon hutan rindang
1f332|pine|pinus cemara hutan
1f335|cactus|kaktus gurun
1f33b|sunflower|bunga matahari
1f338|blossom|bunga sakura mekar
1f339|rose|mawar romantis bunga
1f340|clover|keberuntungan hoki beruntung
1f342|autumn_leaf|daun gugur musim gugur
1f344|mushroom|jamur
26f0|mountain|gunung pegunungan puncak
1f3d6|beach|pantai liburan wisata
1f577|spider|laba-laba
1f578|spider_web|jaring sarang jebakan
1f987|bat|kelelawar
1f43a|wolf|serigala
1f989|owl|burung hantu
1f40d|snake|ular
1f436|dog|anjing
1f431|cat|kucing
1f434|horse|kuda
1f42e|cow|sapi
1f414|chicken|ayam
1f41f|fish|ikan
1f988|shark|hiu
1f418|elephant|gajah
1f981|lion|singa
1f98a|fox|rubah licik
1f43b|bear|beruang
1f412|monkey|monyet
1f41d|bee|lebah madu
1f98b|butterfly|kupu-kupu
1f41c|ant|semut
1f422|turtle|kura-kura lambat
1f407|rabbit|kelinci cepat
1f426|bird|burung
1f985|eagle|elang
2615|coffee|kopi teh minuman panas cangkir kafe
1f375|tea|teh seduh
1f354|burger|burger makanan cepat saji
1f355|pizza|pizza
1f35c|noodles|mie bakso makan ramen
1f35a|rice|nasi makan
1f35e|bread|roti
1f34e|apple|apel buah
1f34c|banana|pisang
1f370|cake_slice|kue manis
1f964|drink|minuman es segar
1f373|cooking|masak goreng telur dapur
1f697|car|mobil kendaraan
1f68c|bus|bus angkutan
1f6b2|bicycle|sepeda
1f3cd|motorcycle|motor sepeda motor
2708|airplane|pesawat terbang bandara
1f680|rocket|roket meluncur startup cepat melesat
1f6a2|ship|kapal pelayaran
1f686|train|kereta api
26fd|fuel|bensin bahan bakar
1f6a8|siren|darurat sirene alarm bahaya polisi
1f56f|candle|lilin penerangan redup
1f526|flashlight|senter cahaya menyorot
1f6aa|door|pintu masuk keluar
1faa6|headstone|kuburan nisan makam pemakaman
1f5dd|old_key|kunci tua antik
1f441|eye|mata mengawasi memperhatikan
26bd|soccer|bola sepak sepakbola olahraga
1f3c0|basketball|basket bola olahraga
1f3cb|weightlifter|angkat beban gym latihan
1f3c3|runner|lari berlari kejar
1f6b6|walker|jalan berjalan melangkah
1f9d8|meditation|meditasi tenang yoga rileks
"""


def _parse():
    out = []
    seen = set()
    for ln in _RAW.strip().splitlines():
        parts = [p.strip() for p in ln.split("|")]
        if len(parts) != 3 or not parts[0] or parts[1] in seen:
            continue
        seen.add(parts[1])
        codes = parts[0]
        out.append({"code": codes, "name": parts[1], "words": parts[2].split(),
                    "glyph": "".join(chr(int(c, 16)) for c in codes.split("_"))})
    return out


EMOJI = _parse()
