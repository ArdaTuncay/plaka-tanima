from ultralytics import YOLO
import cv2
from PIL import Image, ImageTk
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import numpy as np
from collections import Counter
import sqlite3
from datetime import datetime
import threading
import time

class PlakaVideoTanima:
    def __init__(self):
        # Model yolları - kendi yollarınızı buraya girin
        self.model_plaka_tespiti = YOLO(r"C:\Users\LENOVO\Desktop\PlakaTespitSistemiMain\best.pt\plaka_tespit1.pt")
        self.model_karakter_tanima = YOLO(r"C:\Users\LENOVO\Desktop\PlakaTespitSistemiMain\best.pt\plaka_tespit2.pt")
        self.model_karakter_tanima_yeni = YOLO(r"C:\Users\LENOVO\Desktop\PlakaTespitSistemiMain\best.pt\plaka_tespit3.pt")
        
        # Video değişkenleri
        self.video_capture = None
        self.is_playing = False
        self.current_frame = None
        
        # Minimum güven oranı eşiği (ayarlanabilir)
        self.min_guven_orani = 85.0  # %85 altındaki plakalar kaydedilmez
        
        # Plaka geçmişi (aynı plakayı tekrar kaydetmemek için)
        self.plaka_gecmisi = set()
        self.son_plaka_zamani = {}
        
        # Manuel kaydetme için geçici plaka bilgisi
        self.son_tespit_plaka = None
        self.son_tespit_guven = 0.0
        self.son_tespit_zamani = None
        
        # GUI kurulumu
        self.setup_gui()
        self.veritabani_olustur()
        self.plaka_listesini_yukle()
        
    def setup_gui(self):
        """GUI arayüzünü kurar"""
        self.pencere = tk.Tk()
        self.pencere.title("Video Plaka Tanıma Sistemi")
        self.pencere.geometry("1200x700")  # Pencere yüksekliği arttırıldı
        
        # Kontrol paneli
        kontrol_frame = tk.Frame(self.pencere)
        kontrol_frame.pack(pady=10)
        
        self.video_sec_btn = tk.Button(kontrol_frame, text="Video Seç", 
                                      command=self.video_sec, bg="lightblue", font=("Arial", 12))
        self.video_sec_btn.pack(side=tk.LEFT, padx=5)
        
        self.baslat_btn = tk.Button(kontrol_frame, text="Başlat", 
                                   command=self.video_baslat, bg="lightgreen", font=("Arial", 12))
        self.baslat_btn.pack(side=tk.LEFT, padx=5)
        
        self.durdur_btn = tk.Button(kontrol_frame, text="Durdur", 
                                   command=self.video_durdur, bg="lightcoral", font=("Arial", 12))
        self.durdur_btn.pack(side=tk.LEFT, padx=5)
        
        self.resim_sec_btn = tk.Button(kontrol_frame, text="Tek Resim İşle", 
                                      command=self.tek_resim_islem, bg="lightyellow", font=("Arial", 12))
        self.resim_sec_btn.pack(side=tk.LEFT, padx=5)
        
        # Güven oranı ayar kontrolü
        guven_frame = tk.Frame(kontrol_frame)
        guven_frame.pack(side=tk.LEFT, padx=20)
        
        tk.Label(guven_frame, text="Min. Güven Oranı:", font=("Arial", 10)).pack()
        self.guven_var = tk.StringVar(value=str(self.min_guven_orani))
        guven_entry = tk.Entry(guven_frame, textvariable=self.guven_var, width=8, font=("Arial", 10))
        guven_entry.pack()
        guven_entry.bind('<Return>', self.guven_orani_guncelle)
        
        # Ana içerik alanı - yan yana düzenleme
        ana_frame = tk.Frame(self.pencere)
        ana_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        # Video görüntü alanı (sol taraf, büyük)
        video_frame = tk.Frame(ana_frame)
        video_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        
        self.video_label = tk.Label(video_frame, text="Video seçin veya tek resim yükleyin", 
                                   bg="gray", font=("Arial", 14))
        self.video_label.pack(fill=tk.BOTH, expand=True)
        
        # Durum bilgisi
        self.durum_label = tk.Label(video_frame, text="Hazır", font=("Arial", 12), fg="blue")
        self.durum_label.pack(pady=5)
        
        # Sağ panel - plaka listesi ve tespit edilen görüntüler
        sag_panel = tk.Frame(ana_frame, width=350)
        sag_panel.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))
        sag_panel.pack_propagate(False)  # Boyutu sabit tut
        
        # Tespit edilen plaka görüntüsü bölümü
        goruntu_frame = tk.Frame(sag_panel)
        goruntu_frame.pack(fill=tk.X, pady=(0, 10))
        
        tk.Label(goruntu_frame, text="Son Tespit Edilen Araç:", 
                font=("Arial", 12, "bold")).pack()
        
        self.tespit_goruntu_label = tk.Label(goruntu_frame, text="Henüz tespit yok", 
                                           bg="lightgray", width=40, height=8, 
                                           font=("Arial", 10))
        self.tespit_goruntu_label.pack(pady=5)
        
        # Tespit bilgileri
        self.tespit_bilgi_label = tk.Label(goruntu_frame, text="", 
                                         font=("Arial", 10), fg="darkgreen")
        self.tespit_bilgi_label.pack()
        
        # Manuel kaydetme butonu - YENI EKLENEN BÖLÜM
        manuel_kayit_frame = tk.Frame(goruntu_frame)
        manuel_kayit_frame.pack(pady=(10, 0))
        
        self.manuel_kaydet_btn = tk.Button(manuel_kayit_frame, text="Bu Plakayı Kaydet", 
                                          command=self.manuel_plaka_kaydet, 
                                          bg="orange", fg="white", font=("Arial", 11, "bold"),
                                          state="disabled", width=15)
        self.manuel_kaydet_btn.pack()
        
        self.manuel_durum_label = tk.Label(manuel_kayit_frame, text="", 
                                         font=("Arial", 9), fg="red")
        self.manuel_durum_label.pack(pady=(2, 0))
        
        # YENİ EKLENEN - Manuel Plaka Yazma Bölümü
        manuel_yazma_frame = tk.LabelFrame(sag_panel, text="Manuel Plaka Ekleme", 
                                          font=("Arial", 11, "bold"), fg="darkblue")
        manuel_yazma_frame.pack(fill=tk.X, pady=(10, 0))
        
        # Plaka yazma alanı
        yazma_frame = tk.Frame(manuel_yazma_frame)
        yazma_frame.pack(fill=tk.X, padx=5, pady=5)
        
        tk.Label(yazma_frame, text="Plaka:", font=("Arial", 10)).pack(anchor="w")
        self.manuel_plaka_entry = tk.Entry(yazma_frame, font=("Arial", 12), width=15)
        self.manuel_plaka_entry.pack(fill=tk.X, pady=(2, 5))
        self.manuel_plaka_entry.bind('<Return>', self.manuel_plaka_yaz_kaydet)
        
        # Manuel yazma butonları
        yazma_btn_frame = tk.Frame(manuel_yazma_frame)
        yazma_btn_frame.pack(fill=tk.X, padx=5, pady=(0, 10))
        
        self.manuel_yaz_kaydet_btn = tk.Button(yazma_btn_frame, text="Ekle", 
                                              command=self.manuel_plaka_yaz_kaydet, 
                                              bg="darkblue", fg="white", 
                                              font=("Arial", 10, "bold"), width=8)
        self.manuel_yaz_kaydet_btn.pack(side=tk.LEFT, padx=(0, 5))
        
        self.manuel_yaz_temizle_btn = tk.Button(yazma_btn_frame, text="Temizle", 
                                               command=self.manuel_plaka_temizle, 
                                               bg="gray", fg="white", 
                                               font=("Arial", 10), width=8)
        self.manuel_yaz_temizle_btn.pack(side=tk.LEFT)
        
        # Manuel yazma durum mesajı
        self.manuel_yazma_durum = tk.Label(manuel_yazma_frame, text="", 
                                          font=("Arial", 9), fg="blue")
        self.manuel_yazma_durum.pack(pady=(0, 5))
        
        # Plaka listesi bölümü
        liste_frame = tk.Frame(sag_panel)
        liste_frame.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        
        # Liste başlığında otomatik ve manuel ayrımı
        baslik_frame = tk.Frame(liste_frame)
        baslik_frame.pack(fill=tk.X, pady=(0, 5))
        
        tk.Label(baslik_frame, text="Tespit Geçmişi:", 
                font=("Arial", 12, "bold")).pack()
        tk.Label(baslik_frame, text="🟢 Otomatik | 🟠 Manuel | 📝 Yazılan", 
                font=("Arial", 9)).pack()
        
        # Liste kontrol butonları - YENİ EKLENEN
        liste_kontrol_frame = tk.Frame(liste_frame)
        liste_kontrol_frame.pack(fill=tk.X, pady=(0, 5))
        
        self.sil_btn = tk.Button(liste_kontrol_frame, text="Seçileni Sil", 
                                command=self.secili_plaka_sil, 
                                bg="darkred", fg="white", 
                                font=("Arial", 9, "bold"), width=12)
        self.sil_btn.pack(side=tk.LEFT, padx=(0, 5))
        
        self.yenile_btn = tk.Button(liste_kontrol_frame, text="Listeyi Yenile", 
                                   command=self.plaka_listesini_yukle, 
                                   bg="darkgreen", fg="white", 
                                   font=("Arial", 9, "bold"), width=12)
        self.yenile_btn.pack(side=tk.LEFT)
        
        # Scrollbar ile liste
        liste_scroll_frame = tk.Frame(liste_frame)
        liste_scroll_frame.pack(fill=tk.BOTH, expand=True)
        
        scrollbar = tk.Scrollbar(liste_scroll_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.plaka_listbox = tk.Listbox(liste_scroll_frame, yscrollcommand=scrollbar.set, 
                                       font=("Arial", 9), height=12)
        self.plaka_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.plaka_listbox.yview)
        
        # Çift tıklama ile silme özelliği
        self.plaka_listbox.bind('<Double-Button-1>', self.listeden_plaka_sil)
        
    def manuel_plaka_yaz_kaydet(self, event=None):
        """Manuel olarak yazılan plakayı kaydeder"""
        plaka_text = self.manuel_plaka_entry.get().strip().upper()
        
        if not plaka_text:
            self.manuel_yazma_durum.config(text="⚠️ Plaka alanı boş!", fg="red")
            return
        
        # Plaka formatı kontrolü (basit)
        if len(plaka_text) < 6 or len(plaka_text) > 9:
            self.manuel_yazma_durum.config(text="⚠️ Geçersiz plaka formatı!", fg="red")
            return
        
        # Zaten var mı kontrol et
        if plaka_text in self.plaka_gecmisi:
            self.manuel_yazma_durum.config(text="⚠️ Bu plaka zaten kayıtlı!", fg="orange")
            return
        
        try:
            # Veritabanına kaydet
            self.plaka_kaydet(plaka_text, "yazilan", 100.0)
            self.plaka_gecmisi.add(plaka_text)
            
            # Liste güncelle
            zaman_str = datetime.now().strftime("%H:%M:%S")
            liste_text = f"📝 {zaman_str} - {plaka_text} (Manuel)"
            self.plaka_listbox.insert(0, liste_text)
            
            # En fazla 100 kayıt tut
            if self.plaka_listbox.size() > 100:
                self.plaka_listbox.delete(tk.END)
            
            # Başarı mesajı
            self.manuel_yazma_durum.config(text="✅ Plaka başarıyla eklendi!", fg="green")
            self.manuel_plaka_entry.delete(0, tk.END)
            
            print(f"Manuel plaka yazıldı: {plaka_text}")
            
            # 3 saniye sonra mesajı temizle
            self.pencere.after(3000, lambda: self.manuel_yazma_durum.config(text=""))
            
        except Exception as e:
            self.manuel_yazma_durum.config(text=f"❌ Hata: {str(e)}", fg="red")
            
    def manuel_plaka_temizle(self):
        """Manuel plaka yazma alanını temizler"""
        self.manuel_plaka_entry.delete(0, tk.END)
        self.manuel_yazma_durum.config(text="")
        
    def secili_plaka_sil(self):
        """Listeden seçili plakayı siler"""
        secili = self.plaka_listbox.curselection()
        if not secili:
            messagebox.showwarning("Uyarı", "Önce silmek istediğiniz plakayı seçin!")
            return
        
        secili_index = secili[0]
        secili_text = self.plaka_listbox.get(secili_index)
        
        # Plaka metnini ayıkla
        try:
            # Format: "🟢 12:34:56 - 34ABC123 (85.5%)" veya "📝 12:34:56 - 34ABC123 (Manuel)"
            parts = secili_text.split(" - ")
            if len(parts) >= 2:
                plaka_kisim = parts[1].split(" (")[0]  # Plakayı ayıkla
                
                # Onay iste
                onay = messagebox.askyesno("Plaka Silme Onayı", 
                                          f"'{plaka_kisim}' plakasını kalıcı olarak silmek istediğinize emin misiniz?\n\n"
                                          f"Bu işlem geri alınamaz!")
                
                if onay:
                    # Veritabanından sil
                    if self.plaka_veritabanindan_sil(plaka_kisim):
                        # Listeden kaldır
                        self.plaka_listbox.delete(secili_index)
                        # Geçmişten çıkar
                        self.plaka_gecmisi.discard(plaka_kisim)
                        
                        messagebox.showinfo("Başarılı", f"'{plaka_kisim}' plakası başarıyla silindi!")
                        print(f"Plaka silindi: {plaka_kisim}")
                    else:
                        messagebox.showerror("Hata", "Plaka silinirken bir hata oluştu!")
                        
        except Exception as e:
            messagebox.showerror("Hata", f"Plaka bilgisi ayrıştırılamadı: {str(e)}")
            
    def listeden_plaka_sil(self, event):
        """Çift tıklama ile plaka silme"""
        self.secili_plaka_sil()
        
    def plaka_veritabanindan_sil(self, plaka):
        """Plakayı veritabanından siler"""
        try:
            conn = sqlite3.connect('plakalar.db')
            cursor = conn.cursor()
            cursor.execute('DELETE FROM plakalar WHERE plaka = ?', (plaka,))
            conn.commit()
            silinen_sayisi = cursor.rowcount
            conn.close()
            return silinen_sayisi > 0
        except Exception as e:
            print(f"Veritabanından silme hatası: {e}")
            return False
            
    def plaka_listesini_yukle(self):
        """Veritabanından plaka listesini yükler"""
        try:
            conn = sqlite3.connect('plakalar.db')
            cursor = conn.cursor()
            cursor.execute('SELECT plaka, tarih_saat, kaynak, guven_orani FROM plakalar ORDER BY tarih_saat DESC LIMIT 100')
            kayitlar = cursor.fetchall()
            conn.close()
            
            # Listeyi temizle
            self.plaka_listbox.delete(0, tk.END)
            self.plaka_gecmisi.clear()
            
            # Kayıtları listeye ekle
            for plaka, tarih_saat, kaynak, guven in kayitlar:
                self.plaka_gecmisi.add(plaka)
                
                # Zaman formatını düzenle
                try:
                    dt = datetime.strptime(tarih_saat, "%Y-%m-%d %H:%M:%S")
                    zaman_str = dt.strftime("%H:%M:%S")
                except:
                    zaman_str = tarih_saat.split(" ")[1] if " " in tarih_saat else tarih_saat
                
                # Emoji ve metin formatı
                if kaynak == "yazilan":
                    liste_text = f"📝 {zaman_str} - {plaka} (Manuel)"
                elif kaynak == "manuel":
                    liste_text = f"🟠 {zaman_str} - {plaka} ({guven:.1f}%)"
                else:
                    liste_text = f"🟢 {zaman_str} - {plaka} ({guven:.1f}%)"
                
                self.plaka_listbox.insert(tk.END, liste_text)
                
        except Exception as e:
            print(f"Plaka listesi yükleme hatası: {e}")
        
    def manuel_plaka_kaydet(self):
        """Manuel olarak plakayı kaydeder"""
        if not self.son_tespit_plaka:
            self.manuel_durum_label.config(text="Kaydetmek için plaka bulunamadı!", fg="red")
            return
        
        # Onay mesajı göster
        onay = messagebox.askyesno("Manuel Kayıt", 
                                   f"'{self.son_tespit_plaka}' plakasını kaydetmek istediğinize emin misiniz?\n\n"
                                   f"Güven Oranı: %{self.son_tespit_guven:.1f}\n"
                                   f"Tespit Zamanı: {self.son_tespit_zamani}")
        
        if onay:
            # Plakayı veritabanına kaydet (manuel kayıt olarak işaretle)
            self.plaka_kaydet(self.son_tespit_plaka, "manuel", self.son_tespit_guven)
            self.plaka_gecmisi.add(self.son_tespit_plaka)
            
            # GUI'yi güncelle
            zaman_str = datetime.now().strftime("%H:%M:%S")
            liste_text = f"🟠 {zaman_str} - {self.son_tespit_plaka} ({self.son_tespit_guven:.1f}%)"
            self.plaka_listbox.insert(0, liste_text)
            
            # En fazla 100 kayıt tut
            if self.plaka_listbox.size() > 100:
                self.plaka_listbox.delete(tk.END)
            
            # Başarı mesajı
            self.manuel_durum_label.config(text="✓ Plaka başarıyla kaydedildi!", fg="green")
            self.manuel_kaydet_btn.config(state="disabled")
            
            # 3 saniye sonra mesajı temizle
            self.pencere.after(3000, lambda: self.manuel_durum_label.config(text=""))
            
            print(f"Manuel plaka kaydedildi: {self.son_tespit_plaka} (%{self.son_tespit_guven:.1f})")
        
    def guven_orani_guncelle(self, event=None):
        """Minimum güven oranını günceller"""
        try:
            yeni_deger = float(self.guven_var.get())
            if 0 <= yeni_deger <= 100:
                self.min_guven_orani = yeni_deger
                self.durum_label.config(text=f"Min. güven oranı: %{yeni_deger:.1f}")
            else:
                raise ValueError("Güven oranı 0-100 arasında olmalı")
        except ValueError:
            messagebox.showerror("Hata", "Geçerli bir güven oranı girin (0-100)")
            self.guven_var.set(str(self.min_guven_orani))
        
    def veritabani_olustur(self):
        """Veritabanı oluşturur"""
        conn = sqlite3.connect('plakalar.db')
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS plakalar (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plaka TEXT NOT NULL,
                tarih_saat TEXT NOT NULL,
                kaynak TEXT DEFAULT 'video',
                guven_orani REAL DEFAULT 0.0
            )
        ''')
        conn.commit()
        conn.close()
        
    def video_sec(self):
        """Video dosyası seçer"""
        dosya_yolu = filedialog.askopenfilename(
            title="Video Dosyası Seçin",
            filetypes=[("Video files", "*.mp4 *.avi *.mov *.mkv *.wmv"), ("All files", "*.*")]
        )
        
        if dosya_yolu:
            self.video_yolu = dosya_yolu
            self.durum_label.config(text=f"Video seçildi: {dosya_yolu.split('/')[-1]}")
            
    def tek_resim_islem(self):
        """Tek resim işler"""
        dosya_yolu = filedialog.askopenfilename(
            title="Resim Dosyası Seçin",
            filetypes=[("Image files", "*.jpg *.jpeg *.png *.bmp"), ("All files", "*.*")]
        )
        
        if dosya_yolu:
            img = cv2.imread(dosya_yolu)
            if img is not None:
                img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                self.tek_frame_islem(img_rgb, kaynak="resim")
                self.frame_goster(img_rgb)
            else:
                messagebox.showerror("Hata", "Resim yüklenemedi!")
                
    def video_baslat(self):
        """Video işlemeyi başlatır"""
        if not hasattr(self, 'video_yolu'):
            messagebox.showwarning("Uyarı", "Önce bir video dosyası seçin!")
            return
            
        if not self.is_playing:
            self.video_capture = cv2.VideoCapture(self.video_yolu)
            if not self.video_capture.isOpened():
                messagebox.showerror("Hata", "Video açılamadı!")
                return
                
            self.is_playing = True
            self.durum_label.config(text="Video işleniyor...")
            
            # Video işleme thread'ini başlat
            self.video_thread = threading.Thread(target=self.video_islem_dongusu)
            self.video_thread.daemon = True
            self.video_thread.start()
            
    def video_durdur(self):
        """Video işlemeyi durdurur"""
        self.is_playing = False
        if self.video_capture:
            self.video_capture.release()
        self.durum_label.config(text="Video durduruldu")
        
    def video_islem_dongusu(self):
        """Video işleme ana döngüsü"""
        frame_sayaci = 0
        
        while self.is_playing and self.video_capture.isOpened():
            ret, frame = self.video_capture.read()
            
            if not ret:
                self.is_playing = False
                self.durum_label.config(text="Video bitti")
                break
                
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # Her 30 frame'de bir plaka tespiti yap (performans için)
            if frame_sayaci % 30 == 0:
                self.tek_frame_islem(frame_rgb)
                
            # Frame'i göster
            self.frame_goster(frame_rgb)
            
            frame_sayaci += 1
            time.sleep(0.033)  # ~30 FPS
            
        if self.video_capture:
            self.video_capture.release()
            
    def tespit_goruntusunu_goster(self, frame_rgb, plaka_text, guven_orani):
        """Tespit edilen aracın görüntüsünü sağ panelde gösterir"""
        try:
            # Görüntüyü küçük boyuta getir (sağ panel için)
            height, width = frame_rgb.shape[:2]
            max_width, max_height = 300, 200
            
            if width > max_width or height > max_height:
                scale = min(max_width/width, max_height/height)
                new_width = int(width * scale)
                new_height = int(height * scale)
                small_frame = cv2.resize(frame_rgb, (new_width, new_height))
            else:
                small_frame = frame_rgb.copy()
            
            # Tkinter için dönüştür
            img_pil = Image.fromarray(small_frame)
            img_tk = ImageTk.PhotoImage(img_pil)
            
            # Tespit görüntüsünü güncelle
            self.tespit_goruntu_label.config(image=img_tk)
            self.tespit_goruntu_label.image = img_tk  # Referansı tut
            
            # Tespit bilgilerini güncelle
            zaman_str = datetime.now().strftime("%H:%M:%S")
            bilgi_text = f"Plaka: {plaka_text}\nZaman: {zaman_str}\nGüven: {guven_orani:.1f}%"
            self.tespit_bilgi_label.config(text=bilgi_text)
            
            # Manuel kaydetme için bilgileri sakla - GÜNCELLENEN BÖLÜM
            self.son_tespit_plaka = plaka_text
            self.son_tespit_guven = guven_orani
            self.son_tespit_zamani = zaman_str
            
            # Manuel kaydet butonunu güncelle
            if plaka_text not in self.plaka_gecmisi:
                self.manuel_kaydet_btn.config(state="normal")
                if guven_orani < self.min_guven_orani:
                    self.manuel_durum_label.config(text=f"Güven düşük (%{guven_orani:.1f})\nManuel kayıt gerekli", fg="orange")
                else:
                    self.manuel_durum_label.config(text="Otomatik kaydedilecek", fg="green")
            else:
                self.manuel_kaydet_btn.config(state="disabled")
                self.manuel_durum_label.config(text="Bu plaka zaten kayıtlı", fg="gray")
            
        except Exception as e:
            print(f"Tespit görüntüsü gösterme hatası: {e}")
            
    def frame_goster(self, frame_rgb):
        """Frame'i GUI'de gösterir"""
        # Daha büyük video görüntüsü için boyutlandırma
        height, width = frame_rgb.shape[:2]
        max_width, max_height = 1050, 700  # Video alanı büyütüldü
        
        if width > max_width or height > max_height:
            scale = min(max_width/width, max_height/height)
            new_width = int(width * scale)
            new_height = int(height * scale)
            frame_rgb = cv2.resize(frame_rgb, (new_width, new_height))
        
        # Tkinter için dönüştür
        img_pil = Image.fromarray(frame_rgb)
        img_tk = ImageTk.PhotoImage(img_pil)
        
        self.video_label.config(image=img_tk)
        self.video_label.image = img_tk  # Referansı tut
        
    def tek_frame_islem(self, frame_rgb, kaynak="video"):
        """Tek frame üzerinde plaka tespiti yapar - sadece en yüksek güvenli plakayı kaydeder"""
        try:
            # Plaka tespiti
            sonuc_plaka = self.model_plaka_tespiti(frame_rgb)[0]
            
            # Bu frame'deki tüm plaka tespitlerini topla
            frame_tespitleri = []
            
            for box in sonuc_plaka.boxes:
                if box.conf[0] > 0.25:
                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    
                    # Plaka bölgesini kırp
                    plaka_crop = frame_rgb[y1:y2, x1:x2]
                    
                    if plaka_crop.size > 0:
                        # Karakter tanıma
                        tum_sonuclar = self.coklu_model_karakter_tanima(plaka_crop)
                        
                        if tum_sonuclar:
                            en_iyi_plaka = self.en_iyi_sonuc_sec(tum_sonuclar)
                            duzeltilmis_plaka = self.yaygın_hatalari_duzelt(en_iyi_plaka)
                            
                            # Güven oranını hesapla
                            en_iyi_sonuc = max(tum_sonuclar, key=lambda x: x[1])
                            guven_orani = en_iyi_sonuc[1] * 100
                            
                            # Bu tespit bilgilerini listeye ekle
                            frame_tespitleri.append({
                                'plaka': duzeltilmis_plaka,
                                'guven': guven_orani,
                                'konum': (x1, y1, x2, y2),
                                'frame': frame_rgb.copy()
                            })
            
            # En yüksek güven oranına sahip plakayı seç
            if frame_tespitleri:
                en_iyi_tespit = max(frame_tespitleri, key=lambda x: x['guven'])
                
                # Otomatik kaydetme sadece minimum güven oranını geçenler için
                if en_iyi_tespit['guven'] >= self.min_guven_orani:
                    plaka = en_iyi_tespit['plaka']
                    guven = en_iyi_tespit['guven']
                    
                    # Aynı plakayı tekrar kaydetme kontrolü
                    if plaka not in self.plaka_gecmisi:
                        self.plaka_kaydet(plaka, kaynak, guven)
                        self.plaka_gecmisi.add(plaka)
                        
                        # GUI'yi güncelle - otomatik kayıt için yeşil emoji
                        zaman_str = datetime.now().strftime("%H:%M:%S")
                        liste_text = f"🟢 {zaman_str} - {plaka} ({guven:.1f}%)"
                        self.plaka_listbox.insert(0, liste_text)
                        
                        # En fazla 100 kayıt tut
                        if self.plaka_listbox.size() > 100:
                            self.plaka_listbox.delete(tk.END)
                        
                        print(f"Otomatik plaka kaydedildi: {plaka} (%{guven:.1f})")
                
                # Her durumda tespit görüntüsünü göster (manuel kayıt için)
                self.tespit_goruntusunu_goster(en_iyi_tespit['frame'], 
                                             en_iyi_tespit['plaka'], 
                                             en_iyi_tespit['guven'])
                
                # En iyi tespiti çiz (kayıt edilmese bile görsel geri bildirim için)
                x1, y1, x2, y2 = en_iyi_tespit['konum']
                renk = (0, 255, 0) if en_iyi_tespit['guven'] >= self.min_guven_orani else (255, 165, 0)
                cv2.rectangle(frame_rgb, (x1, y1), (x2, y2), renk, 3)
                cv2.putText(frame_rgb, f"{en_iyi_tespit['plaka']} ({en_iyi_tespit['guven']:.1f}%)", 
                           (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.8, renk, 2)
                            
        except Exception as e:
            print(f"Frame işleme hatası: {e}")
    
    def coklu_model_karakter_tanima(self, plaka_crop):
        """İki model ile karakter tanıma"""
        tum_sonuclar = []
        modeller = [self.model_karakter_tanima, self.model_karakter_tanima_yeni]
        
        # Farklı ön işlemeler
        on_islemeler = [plaka_crop]
        
        # Gri ton + histogram eşitleme
        gray = cv2.cvtColor(plaka_crop, cv2.COLOR_RGB2GRAY)
        eq = cv2.equalizeHist(gray)
        on_islemeler.append(cv2.cvtColor(eq, cv2.COLOR_GRAY2RGB))
        
        for on_islenmis in on_islemeler:
            for model in modeller:
                try:
                    sonuc = model(on_islenmis)[0]
                    karakterler = []
                    
                    for box in sonuc.boxes:
                        if box.conf[0] > 0.3:
                            x1_k, y1_k, x2_k, y2_k = box.xyxy[0]
                            x_center = ((x1_k + x2_k) / 2).item()
                            cls_id = int(box.cls[0].item())
                            etiket = sonuc.names[cls_id]
                            guven = box.conf[0].item()
                            karakterler.append((x_center, etiket, guven))
                    
                    karakterler.sort(key=lambda x: x[0])
                    plaka_str = ''.join(k[1] for k in karakterler)
                    
                    if len(plaka_str) >= 6:
                        ortalama_guven = np.mean([k[2] for k in karakterler])
                        tum_sonuclar.append((plaka_str, ortalama_guven))
                        
                except Exception as e:
                    continue
        
        return tum_sonuclar
    
    def en_iyi_sonuc_sec(self, sonuclar):
        """En iyi sonucu seçer"""
        if not sonuclar:
            return "Okunamadı"
        
        uygun_sonuclar = [s for s in sonuclar if 7 <= len(s[0]) <= 8]
        
        if uygun_sonuclar:
            en_iyi = max(uygun_sonuclar, key=lambda x: x[1])
            return en_iyi[0]
        else:
            en_uzun = max(sonuclar, key=lambda x: len(x[0]))
            return en_uzun[0]
    
    def yaygın_hatalari_duzelt(self, plaka):
        """Yaygın OCR hatalarını düzeltir"""
        if len(plaka) >= 7:
            duzeltilmis = ""
            for i, char in enumerate(plaka):
                if i < 2 and char in ['O', 'I', 'S']:
                    if char == 'O': duzeltilmis += '0'
                    elif char == 'I': duzeltilmis += '1'  
                    elif char == 'S': duzeltilmis += '5'
                    else: duzeltilmis += char
                else:
                    duzeltilmis += char
            return duzeltilmis
        return plaka
    
    def plaka_kaydet(self, plaka, kaynak="video", guven_orani=0.0):
        """Plakayı veritabanına kaydeder"""
        conn = sqlite3.connect('plakalar.db')
        cursor = conn.cursor()
        zaman = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute('INSERT INTO plakalar (plaka, tarih_saat, kaynak, guven_orani) VALUES (?, ?, ?, ?)', 
                      (plaka, zaman, kaynak, guven_orani))
        conn.commit()
        conn.close()
        print(f"Plaka kaydedildi: {plaka} ({kaynak}) - Güven: %{guven_orani:.1f}")
    
    def calistir(self):
        """Uygulamayı başlatır"""
        self.pencere.mainloop()

# Uygulamayı başlat
if __name__ == "__main__":
    app = PlakaVideoTanima()
    app.calistir()