import json
import random
import time
import os
import tempfile
import shutil
import threading
import mysql.connector
from mysql.connector import Error
import string
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.firefox_profile import FirefoxProfile
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import subprocess
import ctypes
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional
from collections import deque
import math
import sys
import logging
import psutil
import signal
import glob
import gc
import asyncio
from playwright.async_api import async_playwright

# Android ADB için gerekli
import subprocess

# Geliştirilmiş Arduino HID Keyboard entegrasyonu  
from arduino_typing_improved import ArduinoTypingManager, find_arduino_leonardo

# Arduino HID Keyboard sistemi
print("✅ Arduino HID Keyboard geliştirilmiş yazım sistemi aktiv")

# Log dosyası ayarı
logging.basicConfig(
    filename='error.log',
    level=logging.ERROR,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# Global değişkenler
start_time_global = time.time()

# İstatistik değişkenleri
total_attempts = 0
successful_accounts = 0
verification_count = 0
timeout_errors = 0
profile_errors = 0
cookie_errors = 0
other_errors = 0

# Thread güvenliği için lock
stats_lock = threading.Lock()

# Global Arduino typing instance (thread-safe)
global_arduino_typer = None
arduino_typer_lock = threading.Lock()

# Başarılı hesapların istatistik sistemi
successful_stats = {
    'profiles_used': {},  # Profil adı: kullanım sayısı
    'typing_speeds': [],  # WPM değerleri
    'error_rates': [],    # Hata oranları
    'passwords_generated': [],  # Üretilen şifreler
    'session_details': []  # Detaylı session bilgileri
}

# Başarısız hesapların istatistik sistemi (SMS'e düşenler)
failed_stats = {
    'profiles_used': {},  # Profil adı: kullanım sayısı
    'typing_speeds': [],  # WPM değerleri
    'error_rates': [],    # Hata oranları
    'passwords_generated': [],  # Üretilen şifreler
    'session_details': []  # Detaylı session bilgileri
}

stats_file_lock = threading.Lock()

def log_successful_account_stats(profile_name: str, typing_speed: float, error_rate: float,
                                password: str, gmail: str, recovery_email: str):
    """Başarılı hesap istatistiklerini logla - şifre kombinasyonu dahil"""
    global successful_stats
    
    with stats_file_lock:
        try:
            # Profil istatistiklerini güncelle
            if profile_name in successful_stats['profiles_used']:
                successful_stats['profiles_used'][profile_name] += 1
            else:
                successful_stats['profiles_used'][profile_name] = 1
            
            # Diğer istatistikleri kaydet
            successful_stats['typing_speeds'].append(typing_speed)
            successful_stats['error_rates'].append(error_rate)
            successful_stats['passwords_generated'].append(len(password))
            
            # Şifre pattern analizi
            password_pattern = _analyze_password_pattern(password)
            
            # Detaylı session bilgisi
            session_detail = {
                'timestamp': datetime.now().isoformat(),
                'profile': profile_name,
                'typing_speed_wpm': typing_speed,
                'error_rate_percent': error_rate,
                'password_length': len(password),
                'password_pattern': password_pattern,
                'password_combination': password,  # Şifre kombinasyonu eklendi
                'gmail': gmail,
                'recovery_email': recovery_email,
                'success': True
            }
            successful_stats['session_details'].append(session_detail)
            
            # Dosyaya yaz - şifre kombinasyonu dahil
            with open('successful_accounts_stats.txt', 'a', encoding='utf-8') as f:
                f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | "
                       f"Profil: {profile_name} | "
                       f"Hız: {typing_speed:.1f}WPM | "
                       f"Hata: %{error_rate:.1f} | "
                       f"Şifre: {password} ({len(password)}kar) | "
                       f"Pattern: {password_pattern} | "
                       f"Gmail: {gmail} | "
                       f"Recovery: {recovery_email}\n")
            
            log_essential(f"📊 Başarılı hesap kaydedildi: {profile_name} profili, şifre: {password}")
            
        except Exception as e:
            log_error(f"İstatistik kaydetme hatası: {e}")

def log_failed_account_stats(profile_name: str, typing_speed: float, error_rate: float,
                            password: str, failure_reason: str = "SMS_VERIFICATION"):
    """Başarısız hesap istatistiklerini logla (SMS'e düşenler) - şifre kombinasyonu dahil"""
    global failed_stats
    
    with stats_file_lock:
        try:
            # Profil istatistiklerini güncelle
            if profile_name in failed_stats['profiles_used']:
                failed_stats['profiles_used'][profile_name] += 1
            else:
                failed_stats['profiles_used'][profile_name] = 1
            
            # Diğer istatistikleri kaydet
            failed_stats['typing_speeds'].append(typing_speed)
            failed_stats['error_rates'].append(error_rate)
            failed_stats['passwords_generated'].append(len(password))
            
            # Şifre pattern analizi
            password_pattern = _analyze_password_pattern(password)
            
            # Detaylı session bilgisi
            session_detail = {
                'timestamp': datetime.now().isoformat(),
                'profile': profile_name,
                'typing_speed_wpm': typing_speed,
                'error_rate_percent': error_rate,
                'password_length': len(password),
                'password_pattern': password_pattern,
                'password_combination': password,  # Şifre kombinasyonu eklendi
                'failure_reason': failure_reason,
                'success': False
            }
            failed_stats['session_details'].append(session_detail)
            
            # Başarısız hesapları ayrı dosyaya yaz - şifre kombinasyonu dahil
            with open('failed_accounts_stats.txt', 'a', encoding='utf-8') as f:
                f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | "
                       f"Profil: {profile_name} | "
                       f"Hız: {typing_speed:.1f}WPM | "
                       f"Hata: %{error_rate:.1f} | "
                       f"Şifre: {password} ({len(password)}kar) | "
                       f"Pattern: {password_pattern} | "
                       f"Sebep: {failure_reason}\n")
            
            log_essential(f"📊 Başarısız hesap kaydedildi: {profile_name} profili, şifre: {password}, sebep: {failure_reason}")
            
        except Exception as e:
            log_error(f"Başarısız istatistik kaydetme hatası: {e}")

def _analyze_password_pattern(password: str) -> str:
    """Geliştirilmiş şifre desen analizi - pattern tipini tespit et"""
    
    # Karakter türü analizi
    has_lower = any(c.islower() for c in password)
    has_upper = any(c.isupper() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_special = any(c in '#+%.' for c in password)
    has_underscore = '_' in password
    has_dash = '-' in password
    has_dot = '.' in password
    
    # Pattern tespiti
    pattern_indicators = []
    
    # Uzunluk kategorisi
    if len(password) <= 8:
        pattern_indicators.append('short')
    elif len(password) <= 12:
        pattern_indicators.append('medium')
    else:
        pattern_indicators.append('long')
    
    # Karakter çeşitliliği
    char_types = sum([has_lower, has_upper, has_digit, has_special])
    if char_types >= 4:
        pattern_indicators.append('complex_mix')
    elif char_types == 3:
        pattern_indicators.append('good_mix')
    elif char_types == 2:
        pattern_indicators.append('basic_mix')
    else:
        pattern_indicators.append('simple_mix')
    
    # Özel pattern tespiti
    if has_underscore:
        pattern_indicators.append('underscore')
    if has_dash:
        pattern_indicators.append('dash')
    if has_dot:
        pattern_indicators.append('dot')
    
    # Leet speak tespiti
    leet_chars = ['0', '3', '4', '1', '5', '7']
    if any(c in leet_chars for c in password) and has_lower:
        pattern_indicators.append('leet')
    
    # CamelCase tespiti
    if has_lower and has_upper and not password.isupper() and not password.islower():
        pattern_indicators.append('camelcase')
    
    # Tekrar eden karakter tespiti
    if len(set(password)) < len(password) * 0.7:  # %70'den az benzersiz karakter
        pattern_indicators.append('repeating')
    
    # Klavye dizisi tespiti
    keyboard_sequences = ['qwerty', 'asdf', 'zxcv', '123', '456', '789']
    if any(seq in password.lower() for seq in keyboard_sequences):
        pattern_indicators.append('keyboard')
    
    # Yıl tespiti
    import re
    if re.search(r'20[0-9]{2}', password):
        pattern_indicators.append('year')
    
    return '_'.join(pattern_indicators) if pattern_indicators else 'unknown'

def get_stats_summary():
    """İstatistik özeti döner"""
    with stats_file_lock:
        if not successful_stats['session_details']:
            return "Henüz başarılı hesap yok"
        
        total_successful = len(successful_stats['session_details'])
        avg_speed = sum(successful_stats['typing_speeds']) / len(successful_stats['typing_speeds'])
        avg_error = sum(successful_stats['error_rates']) / len(successful_stats['error_rates'])
        
        # En çok kullanılan profil
        most_used_profile = max(successful_stats['profiles_used'].items(), 
                              key=lambda x: x[1]) if successful_stats['profiles_used'] else ("N/A", 0)
        
        return (f"📊 İstatistik Özeti:\n"
               f"✅ Toplam başarılı: {total_successful}\n"
               f"⚡ Ortalama hız: {avg_speed:.1f} WPM\n"
               f"🎯 Ortalama hata: %{avg_error:.1f}\n"
               f"🏆 En başarılı profil: {most_used_profile[0]} ({most_used_profile[1]} kez)")

def initialize_arduino_on_startup():
    """Program başladığında Arduino'yu hemen başlat"""
    global global_arduino_typer
    
    print_info("🤖 Arduino HID Keyboard bağlantısı kuruluyor...")
    
    with arduino_typer_lock:
        if global_arduino_typer is None:
            global_arduino_typer = ArduinoTypingManager("COM11")  # COM11 port kullan
            if global_arduino_typer.initialize():
                print_success("✅ Arduino HID Keyboard hazır!")
                return True
            else:
                print_error("❌ Arduino HID Keyboard bağlantısı başarısız!")
                return False
    return False

# Resource monitoring variables
cleanup_lock = threading.Lock()
last_cleanup_time = 0
CLEANUP_INTERVAL = 300  # 30 dakika (saniye)
MAX_TEMP_SIZE_GB = 2.0   # 2GB limit
system_cleaner_active = False

# Android ADB uçak modu ayarları
TARGET_DEVICE = "RF8T100X7HE"  # Hedef Android cihaz ID'si

async def restart_zte_modem():
    """ZTE modem arayüzüne girip IP sıfırlar"""
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=['--ignore-certificate-errors'])
            page = await browser.new_page()
            
            try:
                await page.goto("http://192.168.1.1")
                await asyncio.sleep(2)
                
                # ZTE login
                await page.fill('input[type="text"]', "admin")
                await page.fill('input[type="password"]', "814571eNs.") 
                await page.click('button, input[type="submit"]')
                await asyncio.sleep(3)
                
                # Yönetim menüsüne git
                await page.click('text="Yönetim ve Tanı"')
                await asyncio.sleep(2)
                # Yönetim menüsüne git
                await page.click('text="Sistem Yönetimi"')
                await asyncio.sleep(2)            
                # Restart
                await page.click('text="Yeniden Önyükle"')
                await asyncio.sleep(1)
                
                # Onay
                await page.click('text="OK"')
                print("Restart gönderildi, 75 saniye bekleniyor...")
                await asyncio.sleep(75)
                await browser.close()
                
                return True
                
            except Exception as e:
                log_error(f"Modem restart hatası: {e}")
                await browser.close()
                return False
                
    except Exception as e:
        log_error(f"Playwright başlatma hatası: {e}")
        return False

def restart_modem_sync():
    """Modem restart fonksiyonunu senkron olarak çağırır"""
    try:
        return asyncio.run(restart_zte_modem())
    except Exception as e:
        log_error(f"Modem restart senkron hatası: {e}")
        return False



async def restart_superbox_modem():
    """Superbox modem arayüzüne girip IP sıfırlar"""
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=['--ignore-certificate-errors'])
            page = await browser.new_page()
            
            try:
                # Superbox login sayfasına git
                await page.goto("http://192.168.1.1")
                await asyncio.sleep(2)
                
                # Superbox login
                await page.fill('input[name="txtUserName"]', "admin")
                await page.fill('input[id="txtPwd"]', "superonline") 
                await page.click('button[id="btnLogin"], input[id="btnLogin"]')
                await asyncio.sleep(3)
                
                log_essential("✅ Superbox'a giriş yapıldı")
                
                # Others menüsüne git
                await page.goto("https://192.168.1.1/index.html#others")
                await asyncio.sleep(2)
                
                # Restart butonuna tıkla
                await page.click('[data-trans="restart"]')
                await asyncio.sleep(1)
                
                # Yeniden başlat butonuna tıkla
                await page.click('input[value="Yeniden başlat"], button[value="Yeniden başlat"]')
                await asyncio.sleep(1)
                
                # Onay butonuna tıkla
                await page.click('#yesbtn')
                
                log_essential("🔄 Superbox restart gönderildi, 3 dakika bekleniyor...")
                await asyncio.sleep(150)  # 150 saniye = 2.5 dakika
                await browser.close()
                
                return True
                
            except Exception as e:
                log_error(f"Superbox restart hatası: {e}")
                await browser.close()
                return False
                
    except Exception as e:
        log_error(f"Superbox Playwright başlatma hatası: {e}")
        return False

def restart_superbox_sync():
    """Superbox restart fonksiyonunu senkron olarak çağırır"""
    try:
        return asyncio.run(restart_superbox_modem())
    except Exception as e:
        log_error(f"Superbox restart senkron hatası: {e}")
        return False



def force_cleanup_temp(temp_dir):
    """Temp klasörü agresif şekilde temizler"""
    if not temp_dir or not os.path.exists(temp_dir):
        return True
    
    try:
        # Önce normal yöntemle dene
        shutil.rmtree(temp_dir, ignore_errors=True)
        
        # Hala varsa, 3 farklı yöntemle dene
        if os.path.exists(temp_dir):
            # Windows için takeown ve attrib ile force delete
            try:
                subprocess.run(['takeown', '/f', temp_dir, '/r', '/d', 'y'], 
                             capture_output=True, shell=True)
                subprocess.run(['attrib', '-r', f'{temp_dir}\\*.*', '/s'], 
                             capture_output=True, shell=True)
                subprocess.run(['rd', '/s', '/q', temp_dir], 
                             capture_output=True, shell=True)
            except:
                pass
                
        # Son kontrol
        return not os.path.exists(temp_dir)
        
    except Exception as e:
        log_error(f"Force cleanup hatası: {e}")
        return False

def kill_zombie_firefox_processes():
    """Zombie Firefox process'lerini temizler"""
    try:
        killed_count = 0
        for proc in psutil.process_iter(['pid', 'name', 'create_time']):
            try:
                if 'firefox' in proc.info['name'].lower():
                    # 1 saatten eski Firefox process'leri kill et
                    create_time = proc.info['create_time']
                    if time.time() - create_time > 3600:  # 1 saat
                        proc.kill()
                        killed_count += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        
        if killed_count > 0:
            log_essential(f"🧹 {killed_count} zombie Firefox process temizlendi")
            
    except Exception as e:
        log_error(f"Zombie process temizleme hatası: {e}")

def get_adb_devices():
    """Bağlı ADB cihazlarını listeler"""
    try:
        result = subprocess.run(['adb', 'devices'], capture_output=True, text=True, timeout=10)
        if result.returncode != 0:
            log_error("ADB devices komutu başarısız")
            return []
        
        devices = []
        lines = result.stdout.strip().split('\n')
        for line in lines[1:]:  # İlk satır "List of devices attached"
            if line.strip() and '\tdevice' in line:
                device_id = line.split('\t')[0]
                devices.append(device_id)
        
        return devices
        
    except FileNotFoundError:
        log_error("ADB bulunamadı - Android Studio SDK kurulu olduğundan emin olun")
        return []
    except subprocess.TimeoutExpired:
        log_error("ADB devices komutu zaman aşımına uğradı")
        return []
    except Exception as e:
        log_error(f"ADB devices listesi alınırken hata: {e}")
        return []

def toggle_airplane_mode(device_id, enable=True):
    """Belirtilen cihazda uçak modunu açar/kapatır"""
    try:
        mode_text = "AÇILIYOR" if enable else "KAPANIYOR"
        mode_value = "1" if enable else "0"
        mode_state = "true" if enable else "false"
        
        log_essential(f"📱 Cihaz: {device_id} → Uçak modu {mode_text}...")
        
        # Uçak modunu ayarla
        cmd1 = ['adb', '-s', device_id, 'shell', 'su', '-c', f'settings put global airplane_mode_on {mode_value}']
        result1 = subprocess.run(cmd1, capture_output=True, text=True, timeout=15)
        
        if result1.returncode != 0:
            log_error(f"Uçak modu settings komutu başarısız: {result1.stderr}")
            return False
        
        # Broadcast gönder
        cmd2 = ['adb', '-s', device_id, 'shell', 'su', '-c', f'am broadcast -a android.intent.action.AIRPLANE_MODE --ez state {mode_state}']
        result2 = subprocess.run(cmd2, capture_output=True, text=True, timeout=15)
        
        if result2.returncode != 0:
            log_error(f"Uçak modu broadcast komutu başarısız: {result2.stderr}")
            return False
        
        # Kısa bekleme
        time.sleep(2)
        return True
        
    except subprocess.TimeoutExpired:
        log_error(f"Uçak modu komutu zaman aşımına uğradı - Cihaz: {device_id}")
        return False
    except Exception as e:
        log_error(f"Uçak modu {mode_text.lower()} hatası: {e}")
        return False

def airplane_mode_cycle():
    """Hedef cihazda uçak modu döngüsü yapar (açıp kapatır)"""
    try:
        # Bağlı cihazları kontrol et
        devices = get_adb_devices()
        if not devices:
            log_error("Hiç ADB cihazı bulunamadı")
            return False
        
        # Hedef cihazı bul
        if TARGET_DEVICE not in devices:
            log_error(f"Hedef cihaz bulunamadı: {TARGET_DEVICE}")
            log_essential(f"📱 Bağlı cihazlar: {', '.join(devices) if devices else 'Yok'}")
            return False
        
        log_essential(f"🔄 IP değiştirme başlıyor - Hedef cihaz: {TARGET_DEVICE}")
        
        # Uçak modunu aç
        if not toggle_airplane_mode(TARGET_DEVICE, enable=True):
            return False
        
        # Biraz bekle
        time.sleep(2)
        
        # Uçak modunu kapat
        if not toggle_airplane_mode(TARGET_DEVICE, enable=False):
            return False
        
        log_essential(f"✅ IP değiştirme tamamlandı: {TARGET_DEVICE}")
        
        # Ağ bağlantısının düzelmesi için bekle
        time.sleep(5)
        return True
        
    except Exception as e:
        log_error(f"Uçak modu döngüsü hatası: {e}")
        return False

def get_temp_folder_size():
    """Temp klasörünün boyutunu GB olarak döner"""
    try:
        temp_base = os.path.join(tempfile.gettempdir())
        total_size = 0
        
        # firefox_gmail_ ile başlayan klasörleri bul
        firefox_temp_pattern = os.path.join(temp_base, "firefox_gmail_*")
        firefox_dirs = glob.glob(firefox_temp_pattern)
        
        for temp_dir in firefox_dirs:
            try:
                for dirpath, dirnames, filenames in os.walk(temp_dir):
                    for filename in filenames:
                        filepath = os.path.join(dirpath, filename)
                        try:
                            total_size += os.path.getsize(filepath)
                        except:
                            continue
            except:
                continue
                
        return total_size / (1024**3)  # GB'a çevir
        
    except Exception as e:
        log_error(f"Temp boyut hesaplama hatası: {e}")
        return 0

def cleanup_old_temp_folders():
    """Eski temp klasörlerini temizler"""
    try:
        temp_base = os.path.join(tempfile.gettempdir())
        firefox_temp_pattern = os.path.join(temp_base, "firefox_gmail_*")
        firefox_dirs = glob.glob(firefox_temp_pattern)
        
        cleaned_count = 0
        current_time = time.time()
        
        for temp_dir in firefox_dirs:
            try:
                # 2 saatten eski klasörleri sil
                dir_time = os.path.getctime(temp_dir)
                if current_time - dir_time > 7200:  # 2 saat
                    if force_cleanup_temp(temp_dir):
                        cleaned_count += 1
            except:
                continue
        
        if cleaned_count > 0:
            log_essential(f"🧹 {cleaned_count} eski temp klasör temizlendi")
            
        return cleaned_count
        
    except Exception as e:
        log_error(f"Eski temp temizleme hatası: {e}")
        return 0

def force_quit_driver(driver):
    """Driver'ı zorla kapat ve process'leri temizle"""
    if not driver:
        return
    
    try:
        # Driver'ı normal şekilde kapat
        driver.quit()
    except:
        pass
    
    try:
        # Driver process'ini manuel kill et
        if hasattr(driver, 'service') and driver.service.process:
            try:
                driver.service.process.terminate()
                time.sleep(1)
                if driver.service.process.poll() is None:
                    driver.service.process.kill()
            except:
                pass
    except:
        pass
    
    # Garbage collection zorla
    del driver
    gc.collect()

def monitor_system_resources():
    """Sistem kaynaklarını monitor et"""
    try:
        # RAM kullanımı
        memory = psutil.virtual_memory()
        ram_percent = memory.percent
        
        # Disk alanı
        disk = psutil.disk_usage('C:')
        disk_free_gb = disk.free / (1024**3)
        
        # Temp klasör boyutu
        temp_size_gb = get_temp_folder_size()
        
        # Kritik durumları kontrol et
        if temp_size_gb > MAX_TEMP_SIZE_GB:
            log_essential(f"⚠️ UYARI: Temp klasörü {temp_size_gb:.1f}GB - Temizlik başlatılıyor")
            cleanup_old_temp_folders()
            kill_zombie_firefox_processes()
            
        if ram_percent > 85:
            log_essential(f"⚠️ UYARI: RAM kullanımı %{ram_percent:.1f}")
            gc.collect()  # Garbage collection zorla
            
        if disk_free_gb < 1:
            log_essential(f"⚠️ KRİTİK: Disk alanı {disk_free_gb:.1f}GB - Program durduruluyor")
            return False
            
        return True
        
    except Exception as e:
        log_error(f"Resource monitoring hatası: {e}")
        return True

def system_cleaner_thread():
    """Arkaplanda çalışan sistem temizlik thread'i"""
    global system_cleaner_active, last_cleanup_time
    
    system_cleaner_active = True
    log_essential("🧹 Sistem temizlik thread'i başlatıldı")
    
    while system_cleaner_active:
        try:
            current_time = time.time()
            
            # Her 30 dakikada bir tam temizlik
            if current_time - last_cleanup_time > CLEANUP_INTERVAL:
                with cleanup_lock:
                    log_essential("🧹 Periyodik sistem temizliği başlıyor...")
                    
                    # Eski temp klasörleri temizle
                    cleaned_folders = cleanup_old_temp_folders()
                    
                    # Zombie process'leri temizle
                    kill_zombie_firefox_processes()
                    
                    # Sistem kaynaklarını kontrol et
                    monitor_system_resources()
                    
                    # Garbage collection
                    gc.collect()
                    
                    last_cleanup_time = current_time
                    
                    temp_size = get_temp_folder_size()
                    log_essential(f"🧹 Temizlik tamamlandı - Temp boyutu: {temp_size:.1f}GB")
            
            # Her 5 dakikada bir kaynak kontrolü
            if not monitor_system_resources():
                log_essential("🛑 Sistem kaynakları kritik seviyede - Temizlik thread'i durduruluyor")
                break
                
            time.sleep(300)  # 5 dakika bekle
            
        except Exception as e:
            log_error(f"System cleaner thread hatası: {e}")
            time.sleep(60)  # Hata durumunda 1 dakika bekle

def log_error(message):
    """Hataları log dosyasına yazar"""
    logging.error(message)

def log_essential(message):
    """Sadece önemli mesajları ekrana yazdırır"""
    current_time = datetime.now().strftime("%H:%M:%S")
    print(f"{current_time} | {message}")

def update_stats_line():
    """İstatistikleri tek satırda günceller"""
    global total_attempts, successful_accounts, verification_count, start_time_global
    
    with stats_lock:
        elapsed_time = time.time() - start_time_global
        elapsed_minutes = elapsed_time / 60
        
        if total_attempts > 0:
            success_rate = round((successful_accounts / total_attempts) * 100, 1)
        else:
            success_rate = 0
        
        # Dakika başına hesap hesapla
        if elapsed_minutes > 0:
            accounts_per_minute = round(successful_accounts / elapsed_minutes, 1)
        else:
            accounts_per_minute = 0
        
        stats_line = f"\r📊 Deneme: {total_attempts} | ✅ Başarılı: {successful_accounts} | 📈 Oran: %{success_rate} | 📱 SMS: {verification_count} | ⏱️ Süre: {elapsed_minutes:.1f}dk | 🚀 H/dk: {accounts_per_minute}"
        
        # Terminal satırını temizle ve yeni istatistikleri yaz
        print(stats_line, end='', flush=True)

# Eski fonksiyonları basit hale getir (setup için gerekli)
def print_header(text):
    print(f"\n{'='*80}")
    print(f"🎯 {text}")
    print(f"{'='*80}")

def print_success(text):
    print(f"✅ {text}")

def print_error(text):
    print(f"❌ {text}")

def print_warning(text):
    print(f"⚠️ {text}")

def print_info(text):
    print(f"ℹ️ {text}")

def load_config():
    """config.json dosyasını yükler"""
    try:
        with open('config.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print_error(f"Config dosyası yüklenemedi: {e}")
        return None

def get_database_connection():
    """Veritabanı bağlantısı oluşturur"""
    config = load_config()
    if not config:
        return None
    
    try:
        connection = mysql.connector.connect(**config['database']['basla'])
        if connection.is_connected():
            return connection
    except Error as e:
        print_error(f"Veritabanı bağlantı hatası: {e}")
        return None

def get_available_account():
    """kullanım=0 olan rastgele bir hesap getirir ve kullanım=1 yapar (THREAD-SAFE)"""
    connection = get_database_connection()
    if not connection:
        return None
    
    try:
        cursor = connection.cursor(dictionary=True)
        
        # THREAD-SAFE: SELECT FOR UPDATE ile row locking
        connection.start_transaction()
        
        # Kullanılabilir hesabı kilitle ve seç
        cursor.execute("""
            SELECT * FROM hesaplar 
            WHERE kullanim = 0 
            ORDER BY id DESC 
            LIMIT 1 
            FOR UPDATE
        """)
        
        account = cursor.fetchone()
        
        if account:
            # Hesabı direkt sil (tekrar kullanılmasın)
            cursor.execute(
                "DELETE FROM hesaplar WHERE id = %s", 
                (account['id'],)
            )
            connection.commit()
            
            return account
        else:
            connection.rollback()
            return None
        
        return None
            
    except Error as e:
        log_error(f"Veritabanı sorgu hatası: {e}")
        return None
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()

def release_account(account_id):
    """Hesabı tekrar kullanılabilir yapar (kullanım=0)"""
    connection = get_database_connection()
    if not connection:
        return False
    
    try:
        cursor = connection.cursor()
        cursor.execute("UPDATE hesaplar SET kullanim = 0 WHERE id = %s", (account_id,))
        connection.commit()
        return True
    except Error as e:
        print_error(f"Hesap serbest bırakma hatası: {e}")
        return False
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()

def delete_account_from_basla(account_id):
    """Hesabı basla veritabanından siler"""
    connection = get_database_connection()
    if not connection:
        return False
    
    try:
        cursor = connection.cursor()
        cursor.execute("DELETE FROM hesaplar WHERE id = %s", (account_id,))
        connection.commit()
        return True
    except Error as e:
        print_error(f"Hesap silme hatası: {e}")
        return False
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()

def get_all_cookies_json(driver):
    """Tarayıcıdan tüm cookie'leri JSON formatında alır"""
    try:
        # Selenium ile tüm cookie'leri al
        cookies = driver.get_cookies()
        
        # Cookie'leri JSON formatına çevir
        cookies_json = json.dumps(cookies, ensure_ascii=False, indent=2)
        
        return cookies_json
        
    except Exception as e:
        log_error(f"Cookie alma hatası: {e}")
        return None

def save_account_to_s20(mail: str, password: str, recovery_email: str):
    """Hesap bilgilerini s20 veritabanına kaydeder (cookie'siz)"""
    config = load_config()
    if not config:
        return False
    
    try:
        connection = mysql.connector.connect(**config['database']['s20'])
        if connection.is_connected():
            cursor = connection.cursor()
            
            # Sadece temel bilgileri kaydet (cookie yok)
            insert_query = "INSERT INTO hesaplar (mail, parola, kurtarma) VALUES (%s, %s, %s)"
            values = (mail, password, recovery_email)
            
            cursor.execute(insert_query, values)
            connection.commit()
            
            return True
            
    except Error as e:
        print_error(f"s20 veritabanı hatası: {e}")
        return False
    finally:
        if connection and connection.is_connected():
            cursor.close()
            connection.close()

def update_account_cookies(mail: str, cookies_json: str):
    """Hesabın cookie'lerini günceller"""
    config = load_config()
    if not config:
        return False
    
    try:
        connection = mysql.connector.connect(**config['database']['s20'])
        if connection.is_connected():
            cursor = connection.cursor()
            
            # Cookie'leri güncelle
            update_query = "UPDATE hesaplar SET cookie = %s WHERE mail = %s"
            values = (cookies_json, mail)
            
            cursor.execute(update_query, values)
            connection.commit()
            
            return cursor.rowcount > 0
            
    except Error as e:
        log_error(f"Cookie güncelleme hatası: {e}")
        return False
    finally:
        if connection and connection.is_connected():
            cursor.close()
            connection.close()

def clear_all_cookies(driver):
    """Tarayıcının tüm cookie'lerini temizler"""
    try:
        driver.delete_all_cookies()
        return True
    except Exception as e:
        log_error(f"Cookie temizleme hatası: {e}")
        return False

def login_to_google(driver, gmail_address: str, password: str):
    """Google'a giriş yapar"""
    try:
        # Google login sayfasına git
        driver.get("https://accounts.google.com")
        time.sleep(3)
        
        # Email alanını bul ve yaz
        try:
            email_input = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.NAME, "identifier"))
            )
            email_input.clear()
            email_input.send_keys(gmail_address)
            
            # Arduino ile Enter bas
            arduino_press_enter()
            log_essential("📧 Email adresi yazıldı")
            
        except Exception as e:
            log_error(f"Email alanı bulunamadı: {e}")
            return False
        
        time.sleep(4)
        
        # Şifre alanını bul ve yaz
        try:
            password_input = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.NAME, "Passwd"))
            )
            password_input.clear()
            password_input.send_keys(password)
            
            # Arduino ile Enter bas  
            arduino_press_enter()
            log_essential("🔑 Şifre yazıldı")
            
        except Exception as e:
            log_error(f"Şifre alanı bulunamadı: {e}")
            return False
        
        time.sleep(5)
        
        # "Not now" butonunu kontrol et
        try:
            not_now_selectors = [
                "//button[contains(text(), 'Not now')]",
                "//button[contains(text(), 'Şimdi değil')]", 
                "//div[contains(text(), 'Not now')]",
                "//span[contains(text(), 'Not now')]"
            ]
            
            not_now_clicked = False
            for selector in not_now_selectors:
                try:
                    not_now_button = driver.find_element(By.XPATH, selector)
                    if not_now_button.is_displayed() and not_now_button.is_enabled():
                        not_now_button.click()
                        not_now_clicked = True
                        break
                except:
                    continue
            
            if not_now_clicked:
                time.sleep(5)
                
        except Exception as e:
            log_essential("ℹ️ 'Not now' butonu bulunamadı (normal)")
        
        # Google ana sayfasına git
        driver.get("https://google.com")
        time.sleep(3)
        
        # Google servislerini ziyaret et
        google_services = [
            "https://gmail.com/",
            "https://translate.google.com/?sl=tr&tl=en&op=translate",
            "https://ads.google.com/",
            "https://meet.google.com/landing",
            "https://play.google.com/"
        ]
        
        log_essential("🌐 Google servisleri ziyaret ediliyor...")
        for i, service_url in enumerate(google_services, 1):
            try:
                driver.get(service_url)
                time.sleep(random.uniform(2, 4))  # 2-4 saniye bekle
                
                # Servis adını al
                service_name = service_url.split('//')[1].split('.')[0]
                log_essential(f"   {i}/5 {service_name} ziyaret edildi")
                
            except Exception as e:
                log_error(f"Servis ziyareti hatası ({service_url}): {e}")
                continue
        
        log_essential("✅ Tüm Google servisleri ziyaret edildi")
        return True
        
    except Exception as e:
        log_error(f"Google giriş hatası: {e}")
        return False

def generate_random_password():
    """GELİŞTİRİLMİŞ ŞİFRE ÜRETİCİSİ - 30+ yeni pattern + mevcut sistemle uyumlu"""
    
    # Temizlenmiş kelime havuzları - yasak harfler (ş,s,o,ö,g,ğ,u,ü,ı,i) içermez
    word_pools = {
        'common': ['love', 'best', 'red', 'rock', 'fire', 'wind', 'sea', 'joy', 'fun', 'win',
                  'max', 'pro', 'top', 'new', 'hot', 'fast', 'admin', 'super', 'super',
                  'tango', 'correct', 'horse', 'pass', 'word', 'lemon', 'tea', 'mercury',
                  'venus', 'answer', 'alpha', 'beta', 'time', 'money', 'key', 'safe',
                  'house', 'arabesque', 'mix', 'match', 'open', 'sesame', 'binary'],
        
        'emotions': ['happy', 'calm', 'brave', 'kind', 'wise', 'gentle', 'proud',
                    'bold', 'free', 'peace', 'hope', 'dream', 'laugh', 'cheer',
                    'trust', 'faith', 'honor', 'noble', 'pure', 'bright'],
        
        'nature': ['tree', 'leaf', 'river', 'ocean', 'mountain', 'forest', 'flower',
                  'cloud', 'rain', 'snow', 'storm', 'thunder', 'rainbow', 'earth',
                  'stone', 'sand', 'wave', 'breeze', 'frost', 'starlight'],
        
        'tech': ['code', 'data', 'cloud', 'cyber', 'pixel', 'byte', 'chip', 'core',
                'sync', 'link', 'node', 'port', 'hash', 'key', 'net', 'web',
                'api', 'bot', 'app', 'dev', 'sys', 'bit', 'hex', 'bin'],
        
        'abstract': ['truth', 'beauty', 'power', 'energy',
                    'harmony', 'balance', 'unity', 'eternity', 'mystery',
                    'wonder', 'miracle', 'destiny', 'fortune', 'victory', 'triumph'],
        
        'modern': ['viral', 'trend', 'meme', 'epic', 'legend', 'boss', 'queen', 'king',
                  'alpha', 'omega', 'matrix', 'nexus', 'vortex', 'zenith', 'apex',
                  'prime', 'mega', 'tera', 'quantum', 'neural', 'cyber'],
        
        'colors': ['red', 'yellow', 'pink', 'black',
                  'white', 'brown', 'violet', 'crimson', 'azure'],
        
        'keyboard_sequences': ['qwerty', 'asdf', 'zxcv', 'qaz', 'wsx', 'edc', 'rfv', 'tgb'],
        
        'camelcase_words': ['RedFire', 'WhiteCloud', 'BlackStorm']
    }
    
    # Yasak harfler kaldırıldı: s,o,g,u,i,c (ve Türkçe ş,ö,ğ,ü,ı,ç)
    # Sadece izin verilen özel karakterler: #+%.
    char_sets = {
        'lowercase': 'abdefhjklmnpqrtvwxyz',  # s,o,g,u,i,c kaldırıldı
        'uppercase': 'ABDEFHJKLMNPQRTVWXYZ',  # S,O,G,U,I,C kaldırıldı
        'digits': '23456789',
        'special_chars': '#+%.'  # Sadece bu 4 karakter
    }
    
    # YENİ GELİŞTİRİLMİŞ PATTERN'LER - Kullanıcının örneklerine göre
    new_advanced_patterns = [
        # Kullanıcının verdiği örnekler
        'simple_word_number',        # gunes2025 (9)
        'camelcase_symbol_camelcase', # Kitap+Deniz (11)
        'lower_camel_digit_symbol',   # maviYildiz7! (12)
        'keyboard_sequence_digits',   # qwerty12 (8)
        'camelcase_symbol_double_digit', # SunRise#88 (10)
        'digit_lower_symbol_upper_symbol', # 7x!Tango? (8)
        'lower_underscore_digits',    # blue_bird99 (11)
        'leet_speak_dash',           # C0rrect-H0rse (13)
        'word_dot_word',             # pass.word (9)
        'camelcase_symbol_digits',   # LemonTea$202 (12)
        'repeated_symbols',          # 88!!@@++ (8)
        'long_mixed_case',           # sifreUzunlugu16 (15)
        'leet_camelcase',            # M3rcuryVenus (12)
        'colon_word_dash_digits',    # todo:Buyuk-202 (13)
        'digits_word_symbol',        # 42Answer! (9)
        'word_dot_word_simple',      # alpha.beta (10)
        'word_symbol_word_symbol_year', # Sun*Moon*2020 (13)
        'leet_dash_underscore_digit', # R3d-Green_7 (11)
        'repeating_pattern_short',   # 4x4x4x4x (8)
        'complex_leet_symbol',       # Kompleks!S3mbol (14)
        'leet_underscore_camelcase', # T1me_IsMoney (12)
        'camel_digit_symbol_digit',  # Blue7$Sky9 (10)
        'alternating_case_digits',   # zZ99zZ99 (8)
        'word_underscore_symbol_digits', # Moonlight_#12 (13)
        'leet_password_symbol',      # p4ssW0rd! (9)
        'symbol_wrapped_word',       # !!SecureKey!! (12)
        'single_word_digits',        # arabesque21 (11)
        'camel_digit_ampersand',     # Mix4&Match (10)
        'upper_dash_lower_digit',    # OPEN-sesame9 (12)
        'word_binary_sequence',      # Binary101010 (12)
        'compound_dash_digits',      # Safe-House12 (12)
        'turkish_underscore_year_symbol' # Gokyuzu_2025! (13)
    ]
    
    # Mevcut pattern'lerle birleştir
    all_patterns = new_advanced_patterns + [
        # Mevcut temel pattern'ler (seçilmiş)
        'classic_mixed', 'word_number', 'name_year', 'uppercase_start',
        'number_sandwich', 'lowercase_start', 'mixed_case_random',
        'double_word_num', 'capitalized_word', 'compound_words',
        'number_heavy', 'year_style', 'digit_pattern',
        'special_mixed', 'underscore_style', 'dash_style', 'dot_style',
        'alternating_case', 'pattern_repeat', 'reverse_normal',
        'sequential_style', 'gaming_style', 'tech_style', 'nature_style'
    ]
    
    # Yeni pattern'lere daha yüksek ağırlık ver
    pattern_weights = [3] * len(new_advanced_patterns) + [1] * (len(all_patterns) - len(new_advanced_patterns))
    
    # Rastgele pattern seç (yeni pattern'ler daha sık seçilir)
    pattern = random.choices(all_patterns, weights=pattern_weights)[0]
    
    # Uzunluk dağılımı - 8-16 karakter arası
    length_weights = {
        8: 8, 9: 12, 10: 15, 11: 18, 12: 20, 13: 15, 14: 8, 15: 3, 16: 1
    }
    
    target_length = random.choices(
        list(length_weights.keys()),
        weights=list(length_weights.values())
    )[0]
    
    # Pattern'e göre şifre üret
    return _generate_advanced_password_by_pattern(pattern, target_length, word_pools, char_sets)

def _generate_advanced_password_by_pattern(pattern: str, length: int, word_pools: Dict, char_sets: Dict) -> str:
    """Geliştirilmiş pattern bazlı şifre üretimi - 30+ yeni pattern + leet speak + CamelCase"""
    
    # Leet speak dönüşüm tablosu
    leet_map = {'o': '0', 'O': '0', 'a': '4', 'A': '4', 'e': '3', 'E': '3',
                'i': '1', 'I': '1', 's': '5', 'S': '5', 't': '7', 'T': '7'}
    
    def apply_leet_speak(text: str) -> str:
        """Metne leet speak uygula"""
        result = ""
        for char in text:
            if random.random() < 0.6:  # %60 ihtimalle dönüştür
                result += leet_map.get(char, char)
            else:
                result += char
        return result
    
    def get_random_word(category: str = None) -> str:
        """Rastgele kelime al"""
        if category and category in word_pools:
            return random.choice(word_pools[category])
        return random.choice(random.choice(list(word_pools.values())))
    
    def pad_to_length(text: str, target: int) -> str:
        """Metni hedef uzunluğa getir"""
        if len(text) >= target:
            return text[:target]
        
        # Eksik karakterleri tamamla
        remaining = target - len(text)
        filler_chars = char_sets['lowercase'] + char_sets['digits']
        filler = ''.join(random.choice(filler_chars) for _ in range(remaining))
        return text + filler
    
    # YENİ GELİŞTİRİLMİŞ PATTERN'LER
    
    if pattern == 'simple_word_number':
        # gunes2025 (9) - küçük harf + rakam
        word = get_random_word('common').lower()
        year = str(random.randint(2020, 2025))
        base = word + year
        return pad_to_length(base, length)
    
    elif pattern == 'camelcase_symbol_camelcase':
        # Kitap+Deniz (11) - Büyük ilk harf + küçük + sembol + büyük + küçük
        word1 = get_random_word('common').capitalize()
        word2 = get_random_word('nature').capitalize()
        symbol = random.choice(char_sets['special_chars'])
        base = word1 + symbol + word2
        return pad_to_length(base, length)
    
    elif pattern == 'lower_camel_digit_symbol':
        # maviYildiz7! (12) - küçük+Büyük+rak+sembol
        word1 = get_random_word('colors').lower()
        word2 = get_random_word('nature').capitalize()
        digit = random.choice(char_sets['digits'])
        symbol = random.choice(char_sets['special_chars'])
        base = word1 + word2 + digit + symbol
        return pad_to_length(base, length)
    
    elif pattern == 'keyboard_sequence_digits':
        # qwerty12 (8) - klavye dizisi + rakam
        sequence = random.choice(word_pools['keyboard_sequences'])
        digits = ''.join(random.choice(char_sets['digits']) for _ in range(2))
        base = sequence + digits
        return pad_to_length(base, length)
    
    elif pattern == 'camelcase_symbol_double_digit':
        # SunRise#88 (10) - CamelCase + sembol + çift rakam
        word = random.choice(word_pools['camelcase_words'])
        symbol = random.choice(char_sets['special_chars'])
        double_digit = random.choice(char_sets['digits']) * 2
        base = word + symbol + double_digit
        return pad_to_length(base, length)
    
    elif pattern == 'digit_lower_symbol_upper_symbol':
        # 7x!Tango? (8) - rakam + küçük + sembol + Büyük + soru
        digit = random.choice(char_sets['digits'])
        lower = random.choice(char_sets['lowercase'])
        symbol1 = random.choice(char_sets['special_chars'])
        word = get_random_word('common').capitalize()
        symbol2 = random.choice(char_sets['special_chars'])
        base = digit + lower + symbol1 + word + symbol2
        return pad_to_length(base, length)
    
    elif pattern == 'lower_underscore_digits':
        # blue_bird99 (11) - küçük + altçizgi + rakamlar
        word1 = get_random_word('colors').lower()
        word2 = get_random_word('nature').lower()
        digits = ''.join(random.choice(char_sets['digits']) for _ in range(2))
        base = word1 + '_' + word2 + digits
        return pad_to_length(base, length)
    
    elif pattern == 'leet_speak_dash':
        # C0rrect-H0rse (13) - leet (o→0) + tire
        word1 = get_random_word('common').capitalize()
        word2 = get_random_word('nature').capitalize()
        word1_leet = apply_leet_speak(word1)
        word2_leet = apply_leet_speak(word2)
        base = word1_leet + '-' + word2_leet
        return pad_to_length(base, length)
    
    elif pattern == 'word_dot_word':
        # pass.word (9) - küçük + nokta
        word1 = get_random_word('tech').lower()
        word2 = get_random_word('common').lower()
        base = word1 + '.' + word2
        return pad_to_length(base, length)
    
    elif pattern == 'camelcase_symbol_digits':
        # LemonTea$202 (12) - CamelCase + sembol + rakam
        word1 = get_random_word('common').capitalize()
        word2 = get_random_word('nature').capitalize()
        symbol = random.choice(char_sets['special_chars'])
        digits = ''.join(random.choice(char_sets['digits']) for _ in range(3))
        base = word1 + word2 + symbol + digits
        return pad_to_length(base, length)
    
    elif pattern == 'repeated_symbols':
        # 88!!@@++ (8) - rakam + semboller tekrar
        digit = random.choice(char_sets['digits'])
        symbol1 = random.choice(char_sets['special_chars'])
        symbol2 = random.choice(char_sets['special_chars'])
        base = digit * 2 + symbol1 * 2 + symbol2 * 2 + symbol1 * 2
        return pad_to_length(base, length)
    
    elif pattern == 'long_mixed_case':
        # sifreUzunlugu16 (15) - küçük+Büyük+yazı+rak
        word1 = get_random_word('tech').lower()
        word2 = get_random_word('abstract').capitalize()
        digits = ''.join(random.choice(char_sets['digits']) for _ in range(2))
        base = word1 + word2 + digits
        return pad_to_length(base, length)
    
    elif pattern == 'leet_camelcase':
        # M3rcuryVenus (12) - leet rakam + CamelCase
        word1 = get_random_word('common').capitalize()
        word2 = get_random_word('nature').capitalize()
        word1_leet = apply_leet_speak(word1)
        base = word1_leet + word2
        return pad_to_length(base, length)
    
    elif pattern == 'colon_word_dash_digits':
        # todo:Buyuk-202 (13) - iki nokta + tire + rakam
        prefix = random.choice(['todo', 'task', 'work', 'plan'])
        word = get_random_word('common').capitalize()
        digits = ''.join(random.choice(char_sets['digits']) for _ in range(3))
        base = prefix + ':' + word + '-' + digits
        return pad_to_length(base, length)
    
    elif pattern == 'digits_word_symbol':
        # 42Answer! (9) - rakam + Word + sembol
        digits = ''.join(random.choice(char_sets['digits']) for _ in range(2))
        word = get_random_word('common').capitalize()
        symbol = random.choice(char_sets['special_chars'])
        base = digits + word + symbol
        return pad_to_length(base, length)
    
    elif pattern == 'word_dot_word_simple':
        # alpha.beta (10) - nokta ile iki kelime
        word1 = get_random_word('tech').lower()
        word2 = get_random_word('tech').lower()
        base = word1 + '.' + word2
        return pad_to_length(base, length)
    
    elif pattern == 'word_symbol_word_symbol_year':
        # Sun*Moon*2020 (13) - iki kelime + semboller + yıl
        word1 = get_random_word('nature').capitalize()
        word2 = get_random_word('nature').capitalize()
        symbol = random.choice(char_sets['special_chars'])
        year = str(random.randint(2020, 2025))
        base = word1 + symbol + word2 + symbol + year
        return pad_to_length(base, length)
    
    elif pattern == 'leet_dash_underscore_digit':
        # R3d-Green_7 (11) - leet + tire + altçizgi + rakam
        word1 = get_random_word('colors').capitalize()
        word2 = get_random_word('colors').capitalize()
        word1_leet = apply_leet_speak(word1)
        digit = random.choice(char_sets['digits'])
        base = word1_leet + '-' + word2 + '_' + digit
        return pad_to_length(base, length)
    
    elif pattern == 'repeating_pattern_short':
        # 4x4x4x4x (8) - kısa tekrar eden desen
        digit = random.choice(char_sets['digits'])
        letter = random.choice(char_sets['lowercase'])
        pattern_unit = digit + letter
        base = (pattern_unit + pattern_unit + pattern_unit + pattern_unit)[:length]
        return base
    
    elif pattern == 'complex_leet_symbol':
        # Kompleks!S3mbol (14) - Türkçe kökenli ascii + leet + sembol
        word1 = get_random_word('abstract').capitalize()
        symbol = random.choice(char_sets['special_chars'])
        word2 = get_random_word('tech').capitalize()
        word2_leet = apply_leet_speak(word2)
        base = word1 + symbol + word2_leet
        return pad_to_length(base, length)
    
    elif pattern == 'leet_underscore_camelcase':
        # T1me_IsMoney (12) - leet + altçizgi + CamelCase
        word1 = get_random_word('abstract').capitalize()
        word2 = get_random_word('abstract').capitalize()
        word1_leet = apply_leet_speak(word1)
        base = word1_leet + '_' + word2
        return pad_to_length(base, length)
    
    elif pattern == 'camel_digit_symbol_digit':
        # Blue7$Sky9 (10) - CamelCase + rakam + sembol + rakam
        word1 = get_random_word('colors').capitalize()
        word2 = get_random_word('nature').capitalize()
        digit1 = random.choice(char_sets['digits'])
        digit2 = random.choice(char_sets['digits'])
        symbol = random.choice(char_sets['special_chars'])
        base = word1 + digit1 + symbol + word2 + digit2
        return pad_to_length(base, length)
    
    elif pattern == 'alternating_case_digits':
        # zZ99zZ99 (8) - küçük+Büyük+rakam desen
        letter = random.choice(char_sets['lowercase'])
        digit = random.choice(char_sets['digits'])
        base = letter + letter.upper() + digit + digit + letter + letter.upper() + digit + digit
        return pad_to_length(base, length)
    
    elif pattern == 'word_underscore_symbol_digits':
        # Moonlight_#12 (13) - kelime + altçizgi + sembol + rakamlar
        word = get_random_word('nature').capitalize()
        symbol = random.choice(char_sets['special_chars'])
        digits = ''.join(random.choice(char_sets['digits']) for _ in range(2))
        base = word + '_' + symbol + digits
        return pad_to_length(base, length)
    
    elif pattern == 'leet_password_symbol':
        # p4ssW0rd! (9) - leet + Büyük harf + sembol
        word = 'password'
        word_leet = apply_leet_speak(word)
        # İlk harfi büyük yap
        if word_leet:
            word_leet = word_leet[0].upper() + word_leet[1:]
        symbol = random.choice(char_sets['special_chars'])
        base = word_leet + symbol
        return pad_to_length(base, length)
    
    elif pattern == 'symbol_wrapped_word':
        # !!SecureKey!! (12) - sembol ile çevrelenmiş kelime
        word = get_random_word('tech').capitalize() + get_random_word('common').capitalize()
        symbol = random.choice(char_sets['special_chars'])
        base = symbol + symbol + word + symbol + symbol
        return pad_to_length(base, length)
    
    elif pattern == 'single_word_digits':
        # arabesque21 (11) - tek kelime + rakam
        word = get_random_word('modern').lower()
        digits = ''.join(random.choice(char_sets['digits']) for _ in range(2))
        base = word + digits
        return pad_to_length(base, length)
    
    elif pattern == 'camel_digit_ampersand':
        # Mix4&Match (10) - CamelCase + rakam + ampersand
        word1 = get_random_word('common').capitalize()
        word2 = get_random_word('common').capitalize()
        digit = random.choice(char_sets['digits'])
        # & yerine izin verilen sembol kullan
        symbol = random.choice(char_sets['special_chars'])
        base = word1 + digit + symbol + word2
        return pad_to_length(base, length)
    
    elif pattern == 'upper_dash_lower_digit':
        # OPEN-sesame9 (12) - büyük kelime + tire + küçük + rakam
        word1 = get_random_word('common').upper()
        word2 = get_random_word('common').lower()
        digit = random.choice(char_sets['digits'])
        base = word1 + '-' + word2 + digit
        return pad_to_length(base, length)
    
    elif pattern == 'word_binary_sequence':
        # Binary101010 (12) - kelime + ikili rakam dizisi
        word = get_random_word('tech').capitalize()
        binary = ''.join(random.choice(['0', '1']) for _ in range(6))
        base = word + binary
        return pad_to_length(base, length)
    
    elif pattern == 'compound_dash_digits':
        # Safe-House12 (12) - iki kelime + tire + rakam
        word1 = get_random_word('abstract').capitalize()
        word2 = get_random_word('common').capitalize()
        digits = ''.join(random.choice(char_sets['digits']) for _ in range(2))
        base = word1 + '-' + word2 + digits
        return pad_to_length(base, length)
    
    elif pattern == 'turkish_underscore_year_symbol':
        # Gokyuzu_2025! (13) - kelime + altçizgi + yıl + sembol
        word = get_random_word('nature').capitalize()
        year = str(random.randint(2020, 2025))
        symbol = random.choice(char_sets['special_chars'])
        base = word + '_' + year + symbol
        return pad_to_length(base, length)
    
    # MEVCUT PATTERN'LER (Fallback)
    elif pattern == 'classic_mixed':
        chars = char_sets['lowercase'] + char_sets['uppercase'] + char_sets['digits']
        return ''.join(random.choice(chars) for _ in range(length))
    
    elif pattern == 'word_number':
        word = get_random_word()
        remaining = max(0, length - len(word))
        if remaining > 0:
            numbers = ''.join(random.choice(char_sets['digits']) for _ in range(remaining))
            return word + numbers if random.random() < 0.7 else numbers + word
        return word[:length]
    
    elif pattern == 'alternating_case':
        result = []
        for i in range(length):
            if i % 3 == 2:  # Her 3'te bir sayı
                result.append(random.choice(char_sets['digits']))
            elif i % 2 == 0:  # Çift indekslerde küçük harf
                result.append(random.choice(char_sets['lowercase']))
            else:  # Tek indekslerde büyük harf
                result.append(random.choice(char_sets['uppercase']))
        return ''.join(result)
    
    else:
        # Fallback - karışık karakterler (sadece izin verilen)
        all_chars = (char_sets['lowercase'] + char_sets['uppercase'] +
                    char_sets['digits'] + char_sets['special_chars'])
        return ''.join(random.choice(all_chars) for _ in range(length))

def _pad_or_trim_password(text: str, target_length: int, char_sets: Dict) -> str:
    """Şifreyi hedef uzunluğa getir"""
    if len(text) > target_length:
        return text[:target_length]
    elif len(text) < target_length:
        extra_chars = char_sets['lowercase'] + char_sets['digits']
        while len(text) < target_length:
            text += random.choice(extra_chars)
    return text


def _ensure_length(password, target_length, chars):
    """Şifreyi hedef uzunluğa getir"""
    if len(password) > target_length:
        return password[:target_length]
    elif len(password) < target_length:
        while len(password) < target_length:
            password += random.choice(chars)
        return password
    else:
        return password

def load_proxies():
    """proxyler.txt dosyasından proxy listesini yükler - ip:port veya ip:port:user:pass formatı"""
    try:
        with open('proxyler.txt', 'r', encoding='utf-8') as f:
            proxies = []
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if line and ':' in line:
                    parts = line.split(':')
                    
                    if len(parts) == 2:
                        # ip:port formatı (auth yok)
                        try:
                            proxy = {
                                'host': parts[0],
                                'port': int(parts[1]),
                                'username': None,
                                'password': None,
                                'has_auth': False
                            }
                            proxies.append(proxy)
                        except ValueError:
                            print_warning(f"Satır {line_num}: Geçersiz port numarası - {line}")
                            
                    elif len(parts) == 4:
                        # ip:port:user:pass formatı
                        try:
                            proxy = {
                                'host': parts[0],
                                'port': int(parts[1]),
                                'username': parts[2],
                                'password': parts[3],
                                'has_auth': True
                            }
                            proxies.append(proxy)
                        except ValueError:
                            print_warning(f"Satır {line_num}: Geçersiz port numarası - {line}")
                    else:
                        print_warning(f"Satır {line_num}: Geçersiz proxy formatı (ip:port veya ip:port:user:pass) - {line}")
                        
            return proxies
    except Exception as e:
        print_error(f"Proxy dosyası yüklenemedi: {e}")
        return []

def test_proxy_connection(proxy_data):
    """Proxy bağlantısını test et"""
    import socket
    
    try:
        # Socket ile bağlantı testi
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)  # 5 saniye timeout
        result = sock.connect_ex((proxy_data['host'], proxy_data['port']))
        sock.close()
        
        if result == 0:
            return True
        else:
            log_error(f"Proxy bağlantı hatası: {proxy_data['host']}:{proxy_data['port']} - {result}")
            return False
            
    except Exception as e:
        log_error(f"Proxy test hatası: {proxy_data['host']}:{proxy_data['port']} - {e}")
        return False

def get_random_proxy():
    """Rastgele bir proxy döner ve test eder"""
    proxies = load_proxies()
    if not proxies:
        return None
    
    # Maksimum 3 proxy dene
    for attempt in range(min(3, len(proxies))):
        selected_proxy = random.choice(proxies)
        
        # Proxy test et
        if test_proxy_connection(selected_proxy):
            return selected_proxy
        else:
            # Bu proxy'yi listeden çıkar ve başka birini dene
            proxies.remove(selected_proxy)
            if not proxies:
                break
    
    log_error("Çalışan proxy bulunamadı")
    return None

def install_extension_to_driver(driver, extension_path):
    """Extension'ı driver'a yükler"""
    try:
        # Extension klasörünün varlığını kontrol et
        if not os.path.exists(extension_path):
            log_error(f"Extension klasörü bulunamadı: {extension_path}")
            return None
        
        # Manifest dosyasını kontrol et
        manifest_path = os.path.join(extension_path, "manifest.json")
        if not os.path.exists(manifest_path):
            log_error(f"manifest.json bulunamadı: {manifest_path}")
            return None
        
        # Extension'ı yükle
        extension_id = driver.install_addon(extension_path, temporary=True)
        
        return extension_id
        
    except Exception as e:
        log_error(f"Extension yükleme hatası: {e}")
        return None

def get_extension_uuid(driver):
    """Extension'ın gerçek UUID'sini alır"""
    try:
        driver.get("about:debugging#/runtime/this-firefox")
        time.sleep(3)
        
        debug_items = driver.find_elements(By.CSS_SELECTOR, ".debug-target-item")
        
        for item in debug_items:
            try:
                name_element = item.find_element(By.CSS_SELECTOR, ".debug-target-item__name")
                if "Simple Cookie Importer" in name_element.text:
                    # Manifest linkinden UUID çıkar
                    manifest_links = item.find_elements(By.CSS_SELECTOR, "a[href*='manifest.json']")
                    for link in manifest_links:
                        href = link.get_attribute("href")
                        if "moz-extension://" in href:
                            uuid = href.split("moz-extension://")[1].split("/")[0]
                            return uuid
            except:
                continue
        
        return None
        
    except Exception as e:
        print_error(f"UUID alma hatası: {e}")
        return None

def import_cookies_via_extension(driver, cookies_content, extension_id):
    """Extension ile cookie'leri import eder"""
    try:
        # Extension UUID'sini al
        internal_uuid = get_extension_uuid(driver)
        if not internal_uuid:
            # Extension ID'yi direkt kullanmayı dene
            internal_uuid = extension_id
        
        # Import sayfasına git
        import_url = f"moz-extension://{internal_uuid}/import.html"
        driver.get(import_url)
        
        # Import sayfasının yüklenmesini bekle
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "cookiesInput"))
        )
        
        # All Domains checkbox'ını kontrol et
        all_domains_checkbox = driver.find_element(By.ID, "allDomainsCheckbox")
        if not all_domains_checkbox.is_selected():
            all_domains_checkbox.click()
        
        # Cookie'leri JavaScript ile yapıştır
        js_script = f"""
        var textarea = document.getElementById('cookiesInput');
        if (textarea) {{
            textarea.value = {repr(cookies_content)};
            textarea.dispatchEvent(new Event('input', {{ bubbles: true }}));
            textarea.dispatchEvent(new Event('change', {{ bubbles: true }}));
        }}
        """
        driver.execute_script(js_script)
        
        time.sleep(1)
        
        # Import butonuna bas
        import_button = driver.find_element(By.ID, "importBtn")
        import_button.click()
        
        time.sleep(2)
        return True
        
    except Exception as e:
        log_error(f"Cookie import hatası: {e}")
        return False

def start_firefox_with_extension(proxy_data=None, headless=False, thread_id=None):
    """ÇOK İNSTANCE DESTEKLİ Firefox başlatma - Her thread bağımsız"""
    try:
        # Thread ID'sini log için hazırla
        thread_info = f"Thread {thread_id}" if thread_id else "Ana Thread"
        
        # Temp profil oluştur - thread spesifik
        temp_dir = tempfile.mkdtemp(prefix=f"firefox_gmail_t{thread_id}_" if thread_id else "firefox_gmail_")
        
        # Firefox profile oluştur
        profile = FirefoxProfile(temp_dir)
        
        # Proxy ayarları (HTTP proxy)
        if proxy_data:
            profile.set_preference("network.proxy.type", 1)  # Manual proxy
            
            # HTTP proxy ayarları
            profile.set_preference("network.proxy.http", proxy_data['host'])
            profile.set_preference("network.proxy.http_port", proxy_data['port'])
            
            # HTTPS proxy için de aynı ayarları kullan
            profile.set_preference("network.proxy.ssl", proxy_data['host'])
            profile.set_preference("network.proxy.ssl_port", proxy_data['port'])
            
            # FTP proxy (isteğe bağlı)
            profile.set_preference("network.proxy.ftp", proxy_data['host'])
            profile.set_preference("network.proxy.ftp_port", proxy_data['port'])
            
            # Auth varsa ayarla (HTTP proxy auth)
            if proxy_data['has_auth'] and proxy_data['username'] and proxy_data['password']:
                # HTTP proxy authentication
                profile.set_preference("network.proxy.http_username", proxy_data['username'])
                profile.set_preference("network.proxy.http_password", proxy_data['password'])
                profile.set_preference("network.proxy.ssl_username", proxy_data['username'])
                profile.set_preference("network.proxy.ssl_password", proxy_data['password'])
                profile.set_preference("signon.autologin.proxy", True)
            
            # Proxy bypass ayarları
            profile.set_preference("network.proxy.no_proxies_on", "")
            profile.set_preference("network.proxy.share_proxy_settings", True)
        else:
            profile.set_preference("network.proxy.type", 0)  # Direct connection
        
        
        # Firefox options
        options = Options()
        
        # Firefox binary path (anti-detection için)
        firefox_path = r"C:\firefox-yeni\obj-x86_64-pc-windows-msvc\dist\bin\firefox.exe"
        options.binary_location = firefox_path
        
        options.profile = profile
        options.add_argument("--new-instance")
        
        # Çoklu instance için kritik - her thread ayrı profil
        if thread_id:
            options.add_argument(f"--no-remote")
            options.add_argument(f"--new-instance")
        
        # Headless mod
        if headless:
            options.add_argument("--headless")
        
        # Driver başlat
        log_essential(f"🚀 {thread_info} - Firefox başlatılıyor...")
        driver = webdriver.Firefox(options=options)
        
        # PID'i hemen al
        firefox_pid = None
        try:
            if hasattr(driver, 'service') and hasattr(driver.service, 'process') and driver.service.process:
                firefox_pid = driver.service.process.pid
        except Exception as e:
            log_error(f"{thread_info} - PID alma hatası: {e}")
        
        # Firefox'u SADECE BU THREAD için odakla (Arduino için kritik!)
        if not headless:
            bring_firefox_to_front(driver, thread_id)
        
        # Extension'ı driver başladıktan sonra yükle
        extension_path = "simple_cookie_importer"
        extension_id = install_extension_to_driver(driver, extension_path)
        
        if not extension_id:
            log_error(f"{thread_info} - Extension yüklenemedi")
            driver.quit()
            return None, None
        
        log_essential(f"✅ {thread_info} - Firefox hazır (PID: {firefox_pid})")
        
        return driver, temp_dir
        
    except Exception as e:
        thread_info = f"Thread {thread_id}" if thread_id else "Ana Thread"
        log_error(f"{thread_info} - Firefox başlatma hatası: {e}")
        return None, None

def bring_firefox_to_front(driver, thread_id=None):
    """Firefox penceresi odaklama - Win32 API ile güçlendirilmiş sistem"""
    try:
        # Win32 API import
        import win32gui
        import win32con
        import win32api
        
        # Firefox penceresini bul
        hwnd = win32gui.FindWindow("MozillaWindowClass", None)
        if hwnd == 0:
            log_essential(f"⚠️ Thread {thread_id} - Firefox penceresi bulunamadı, JavaScript ile odaklama yapılacak")
            
            # JavaScript ile temel odaklama
            try:
                driver.execute_script("window.focus();")
                driver.execute_script("window.scrollTo(0, 0);")
                driver.maximize_window()
            except Exception:
                pass
            return False
        else:
            # Win32 API ile güçlü odaklama
            # 1. Pencere minimize durumundaysa geri getir
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            
            # 2. Öne getir
            win32gui.SetForegroundWindow(hwnd)
            
            # 3. Aktif yap
            try:
                win32gui.SetActiveWindow(hwnd)
            except:
                pass
            
            # 4. Pencereyi en üste getir
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOP, 0, 0, 0, 0,
                                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
            
            log_essential(f"✅ Thread {thread_id} - Firefox penceresi Win32 API ile odaklandı!")
            
            # 5. JavaScript ile additional odaklama
            try:
                driver.execute_script("window.focus();")
                driver.execute_script("document.body.click();") if driver.execute_script("return document.body;") else None
                driver.maximize_window()
            except Exception:
                pass
            
            return True
        
    except Exception as e:
        log_essential(f"⚠️ Thread {thread_id} - Win32 API odaklama hatası: {e}")
        # Fallback: Sadece pencereyi maximize et (JavaScript odaklama kaldırıldı)
        try:
            driver.maximize_window()
        except Exception:
            pass
        return False


def get_global_arduino_typer_instance(port: str = "COM3"):
    """Thread-safe Arduino typer instance döner"""
    global global_arduino_typer
    
    with arduino_typer_lock:
        if global_arduino_typer is None:
            global_arduino_typer = ArduinoTypingManager(port)
            if not global_arduino_typer.initialize():
                log_error("❌ Arduino typer başlatılamadı!")
                return None
        return global_arduino_typer

def arduino_type_password(password, port="COM11"):
    """Arduino ile gelişmiş şifre yazımı - YENİ API"""
    try:
        arduino_typer = get_global_arduino_typer_instance(port)
        if not arduino_typer:
            log_error("Arduino typer alınamadı")
            return False
            
        return arduino_typer.type_password_perfect(password)
        
    except Exception as e:
        log_error(f"Arduino yazım hatası: {e}")
        return False

def arduino_press_tab(port="COM3"):
    """Arduino ile TAB tuşuna bas - İnsansı bekleme ile"""
    try:
        arduino_typer = get_global_arduino_typer_instance(port)
        if not arduino_typer:
            return False
            
        # Arduino TAB basma
        result = arduino_typer.send_tab_key()
        
        if result:
            # TAB sonrası insansı bekleme - çok çeşitli
            tab_patterns = [
                (0.2, 0.4),    # Hızlı geçiş
                (0.3, 0.6),    # Normal geçiş
                (0.4, 0.8),    # Yavaş geçiş
                (0.6, 1.2),    # Düşünceli geçiş
                (0.8, 1.8),    # Tereddütlü geçiş
                (0.1, 0.25),   # Çok hızlı
                (1.0, 2.5),    # Çok tereddütlü (nadir)
                (0.25, 0.55),  # Orta tempo
                (0.15, 0.9),   # Değişken tempo
                (1.5, 3.2),    # Çok yavaş (çok nadir)
            ]
            
            weights = [3, 4, 3, 2, 2, 2, 1, 3, 2, 0.3]
            min_delay, max_delay = random.choices(tab_patterns, weights=weights)[0]
            
            tab_delay = random.uniform(min_delay, max_delay)
            
            # Arduino profil bilgisi varsa ekstra modifikasyon
            if arduino_typer.current_profile:
                profile = arduino_typer.current_profile
                if 'hesitation_rate' in profile and profile['hesitation_rate'] > 0.6:
                    tab_delay *= random.uniform(1.2, 1.8)
                elif 'confidence' in profile and profile['confidence'] > 0.8:
                    tab_delay *= random.uniform(0.7, 1.0)
            
            time.sleep(tab_delay)
        
        return result
    except Exception as e:
        log_error(f"Arduino TAB hatası: {e}")
        return False

def arduino_press_enter(port="COM3"):
    """Arduino ile ENTER tuşuna bas - Çok değişken bekleme süreleri"""
    try:
        arduino_typer = get_global_arduino_typer_instance(port)
        if not arduino_typer:
            return False
            
        # Arduino ENTER basma
        result = arduino_typer.send_enter_key()
        
        if result:
            # ENTER sonrası çok çeşitli düşünme süreleri
            enter_thinking_patterns = [
                (0.3, 0.6),    # Hızlı onay
                (0.4, 0.9),    # Normal onay
                (0.6, 1.2),    # Dikkatli onay
                (0.8, 1.6),    # Tereddütlü onay
                (1.0, 2.2),    # Çok dikkatli
                (0.2, 0.4),    # Çok hızlı onay
                (1.5, 3.5),    # Çok tereddütlü (nadir)
                (0.5, 1.0),    # Orta tempo
                (0.35, 1.8),   # Değişken tempo  
                (2.0, 4.5),    # Ultra yavaş (çok nadir)
                (0.1, 0.3),    # Ani karar
                (0.7, 1.4),    # Düşünceli
                (1.2, 2.8),    # Çok düşünceli
                (0.45, 0.85),  # Dengeli
                (0.9, 2.1),    # Yavaş karar
            ]
            
            # Ağırlıklı seçim - normal süreler daha sık
            weights = [4, 5, 4, 3, 2, 2, 0.5, 4, 3, 0.2, 2, 3, 2, 4, 2]
            min_delay, max_delay = random.choices(enter_thinking_patterns, weights=weights)[0]
            
            enter_delay = random.uniform(min_delay, max_delay)
            
            # Arduino profil bazlı modifikasyon
            if arduino_typer.current_profile:
                profile = arduino_typer.current_profile
                
                # Tereddütlü tipler çok daha fazla bekler
                if 'hesitation_rate' in profile and profile['hesitation_rate'] > 0.7:
                    enter_delay *= random.uniform(1.4, 2.3)
                # Özgüvenli tipler daha az bekler
                elif 'confidence' in profile and profile['confidence'] > 0.85:
                    enter_delay *= random.uniform(0.6, 0.9)
                # Yavaş yazanlar daha çok düşünür
                elif 'base_wpm' in profile and profile['base_wpm'] < 25:
                    enter_delay *= random.uniform(1.2, 1.7)
                # Hızlı yazanlar hızlı karar verir
                elif 'base_wpm' in profile and profile['base_wpm'] > 65:
                    enter_delay *= random.uniform(0.7, 1.0)
                # Mükemmeliyetçi tipler ekstra kontrol eder
                elif 'accuracy' in profile and profile['accuracy'] > 0.95:
                    enter_delay *= random.uniform(1.1, 1.5)
            
            time.sleep(enter_delay)
        
        return result
    except Exception as e:
        log_error(f"Arduino ENTER hatası: {e}")
        return False


def _arduino_send_shift_tab():
    """Arduino ile Shift+Tab tuş kombinasyonu gönder"""
    try:
        # Arduino'ya özel komut gönder
        response = arduino_send_command("SHIFT_TAB")
        return response == "SHIFT_TAB_DONE"
    except Exception as e:
        log_error(f"Arduino Shift+Tab hatası: {e}")
        return False

def _arduino_clear_field():
    """Arduino ile aktif alanı temizle (Ctrl+A + Delete)"""
    try:
        # Arduino'ya temizleme komutu gönder
        response = arduino_send_command("CLEAR_FIELD")
        return response == "CLEAR_FIELD_DONE"
    except Exception as e:
        log_error(f"Arduino alan temizleme hatası: {e}")
        return False

def process_single_account(use_proxy=False, headless=False, enable_cookies=True):
    """Tek hesap işleme fonksiyonu"""
    global total_attempts, successful_accounts, verification_count
    global timeout_errors, profile_errors, cookie_errors, other_errors
    
    start_time = time.time()
    driver = None
    temp_dir = None
    
    try:
        # Hesap al
        account_data = get_available_account()
        if not account_data:
            with stats_lock:
                other_errors += 1
            return False
        
        # Proxy ayarları
        proxy_data = None
        if use_proxy:
            proxy_data = get_random_proxy()
            if not proxy_data:
                log_error("Proxy alınamadı")
                return False
        
        # Firefox başlat
        result = start_firefox_with_extension(proxy_data, headless)
        if not result or len(result) != 2:
            log_error("Firefox başlatılamadı")
            with stats_lock:
                profile_errors += 1
            return False
        
        driver, temp_dir = result
        
        # Extension ID'yi al - Firefox'ta extension yüklendikten sonra UUID döner
        time.sleep(2)  # Extension yüklenmesi için bekleme
        
        # Cookie import et
        if not import_cookies_via_extension(driver, account_data['cookie'], None):
            log_error("Cookie import başarısız")
            with stats_lock:
                cookie_errors += 1
            return False
        
        # Gerçek deneme başladı
        with stats_lock:
            total_attempts += 1
        update_stats_line()
        
        # Hedef URL'ye git
        driver.get(account_data['link'])
        
        # Sayfa yüklenene kadar bekle
        WebDriverWait(driver, 30).until(
            EC.presence_of_element_located((By.TAG_NAME, "body"))
        )
        time.sleep(3)
        
        # URL kontrolü - unknownerror kontrolü
        current_url = driver.current_url
        if "unknownerror" in current_url.lower():
            log_essential("❌ Hatalı URL tespit edildi - unknownerror")
            log_error(f"Hatalı URL: {current_url}")
            with stats_lock:
                other_errors += 1
            return False
        
        log_essential("🌐 Link açıldı.")
        #time.sleep(999999)
        
        # Şifre üret
        random_password = generate_random_password()
        
        # İLK ŞİFRE ALANINA YAZMA (ARDUINO İLE)
        log_essential("🔑 Arduino ile şifre yazılıyor...")
        
        # İlk şifre alanını bul ve fokusla
        try:
            # Şifre alanlarını bul
            password_fields = driver.find_elements(By.CSS_SELECTOR, 'input[type="password"]')
            if len(password_fields) < 2:
                log_error("2 şifre alanı bulunamadı")
                return False
            
            # İlk şifre alanına fokusla
            #first_password_field = password_fields[0]
            #first_password_field.click()
            time.sleep(0.5)  # Arduino için biraz daha bekle
            
            # Global Arduino instance'ını kullan (zaten program başında başlatıldı)
            if not global_arduino_typer:
                log_error("Arduino typer mevcut değil - sistem hatası")
                return False
            
            # İstatistik için profil seçimi ve yazım hızı takibi
            selected_profile = global_arduino_typer.select_dynamic_profile()
            typing_start_time = time.time()
            
            # İlk şifre alanı - mükemmel şifre yazımı
            if not global_arduino_typer.type_password_perfect(random_password):
                log_error("Arduino şifre yazma başarısız")
                return False
                
            log_essential(f"✅ Arduino ile 1. şifre yazıldı: {random_password}")
            
            # 1. Şifre girişi sonrası düşünme süresi - bazen düşünsün bazen düşünmesin
            post_password_thinking = random.random() < 0.35  # %35 ihtimalle düşünsün
            
            if post_password_thinking:
                # Düşünme süreleri çok çeşitli
                thinking_patterns = [
                    (0.4, 0.8),    # Kısa düşünme
                    (0.6, 1.2),    # Orta düşünme
                    (0.8, 1.6),    # Uzun düşünme
                    (1.0, 2.2),    # Çok uzun düşünme
                    (0.2, 0.5),    # Çok kısa düşünme
                    (1.5, 3.0),    # Ultra uzun düşünme (nadir)
                    (0.3, 1.4),    # Değişken düşünme
                    (0.7, 1.8),    # Ortalama uzun
                    (2.0, 4.0),    # Çok tereddütlü (çok nadir)
                    (0.1, 0.3),    # Mini düşünme
                ]
                
                weights = [4, 3, 3, 2, 2, 0.5, 3, 2, 0.3, 2]
                min_think, max_think = random.choices(thinking_patterns, weights=weights)[0]
                
                thinking_time = random.uniform(min_think, max_think)
                
                # Profil bazlı düşünme modifikasyonu
                if selected_profile:
                    # Bu profil bilgilerini Arduino typer'dan al
                    if hasattr(global_arduino_typer, 'profiles') and selected_profile in global_arduino_typer.profiles:
                        profile_data = global_arduino_typer.profiles[selected_profile]
                        
                        # Tereddütlü profiller daha fazla düşünür
                        if hasattr(profile_data, 'hesitation_rate') and profile_data.hesitation_rate > 0.6:
                            thinking_time *= random.uniform(1.3, 2.0)
                        # Özgüvenli profiller daha az düşünür  
                        elif hasattr(profile_data, 'confidence') and profile_data.confidence > 0.8:
                            thinking_time *= random.uniform(0.6, 0.9)
                        # Yavaş yazanlar daha çok düşünür
                        elif hasattr(profile_data, 'base_wpm') and profile_data.base_wpm < 30:
                            thinking_time *= random.uniform(1.1, 1.5)
                
                log_essential(f"🤔 1. şifre sonrası düşünme: {thinking_time:.1f}s")
                time.sleep(thinking_time)
            else:
                log_essential("⚡ 1. şifre sonrası direkt devam")
                # Düşünmeyenlerin de kısa bir beklemesi var
                time.sleep(random.uniform(0.1, 0.3))
            
            # Arduino ile TAB tuşuna bas (2. şifre alanına geç) - İnsansı bekleme ile
            if not arduino_press_tab():  # Artık insansı bekleme dahili
                log_error("Arduino TAB basma başarısız")
                return False
            
            log_essential("✅ Arduino ile TAB tuşuna basıldı")
            
            # 2. şifre alanına geçiş sonrası kısa düşünme/hazırlanma
            prep_for_second_patterns = [
                (0.2, 0.4),    # Hızlı hazırlık
                (0.3, 0.6),    # Normal hazırlık  
                (0.4, 0.9),    # Yavaş hazırlık
                (0.1, 0.25),   # Çok hızlı
                (0.6, 1.4),    # Çok yavaş hazırlık
                (0.25, 0.7),   # Orta tempo
                (0.8, 2.0),    # Tereddütlü hazırlık (nadir)
                (0.15, 0.45),  # Kısa hazırlık
            ]
            
            weights = [3, 4, 3, 2, 1, 3, 0.5, 3]
            min_prep, max_prep = random.choices(prep_for_second_patterns, weights=weights)[0]
            
            prep_time = random.uniform(min_prep, max_prep)
            time.sleep(prep_time)
            
            # Nadir hata senaryosu kontrolü (%15 ihtimal)
            make_mistake_scenario = random.random() < 0.15
            
            if make_mistake_scenario:
                log_essential("🎭 İnsansı hata senaryosu başlıyor...")
                
                # 1. YANLIŞ şifre yaz
                wrong_password = random_password[:-1] + '9'  # Basit hata: son karakteri değiştir
                if not global_arduino_typer.type_password_perfect(wrong_password):
                    log_error("Arduino 2. şifre (yanlış) yazma başarısız")
                    return False
                
                log_essential(f"🔄 Arduino ile 2. şifre YANLIŞ yazıldı: {wrong_password}")
                
                # 2. ENTER tuşuna bas (hata verecek)
                time.sleep(random.uniform(0.4, 0.8))
                if not global_arduino_typer.send_enter_key():
                    log_error("Arduino ENTER basma başarısız")
                    return False
                
                log_essential("⚠️ Arduino ile ENTER basıldı - Hata bekleniyor...")
                
                # 3. Hata mesajını bekle ve fark etme süresi
                time.sleep(random.uniform(1.8, 2.5))  # 2 saniye civarı bekleme
                
                # 4. 2. şifre alanını temizle ve DOĞRU şifreyi yaz
                log_essential("🔧 Hatayı fark etti - Düzeltme yapılıyor...")
                
                # Shift+Tab ile ilk alana geri dön
                time.sleep(random.uniform(0.2, 0.4))
                if not _arduino_send_shift_tab():
                    log_error("Arduino Shift+Tab başarısız")
                
                # İlk alanı temizle ve doğru şifreyi yaz
                time.sleep(random.uniform(0.3, 0.6))
                if not _arduino_clear_field():
                    log_error("Arduino alan temizleme başarısız")
                
                time.sleep(random.uniform(0.2, 0.4))
                if not global_arduino_typer.type_password(random_password, use_profile=False):
                    log_error("Arduino 1. şifre düzeltme başarısız")
                    return False
                
                log_essential(f"✅ Arduino ile 1. şifre düzeltildi: {random_password}")
                
                # Tab ile 2. alana geç
                time.sleep(random.uniform(0.3, 0.6))
                if not global_arduino_typer.send_tab_key():
                    log_error("Arduino TAB başarısız")
                    return False
                
                # 2. alanı temizle ve doğru şifreyi yaz
                time.sleep(random.uniform(0.2, 0.4))
                if not _arduino_clear_field():
                    log_error("Arduino alan temizleme başarısız")
                
                time.sleep(random.uniform(0.2, 0.4))
                if not global_arduino_typer.type_password(random_password, use_profile=False):
                    log_error("Arduino 2. şifre düzeltme başarısız")
                    return False
                
                log_essential(f"✅ Arduino ile 2. şifre düzeltildi: {random_password}")
                
                # Hata düzeltme senaryosunda 2 kere TAB bas sonra ENTER
                time.sleep(random.uniform(0.3, 0.6))
                if not global_arduino_typer.send_tab_key():
                    log_error("Arduino 1. TAB başarısız")
                    return False
                
                time.sleep(random.uniform(0.2, 0.4))
                if not global_arduino_typer.send_tab_key():
                    log_error("Arduino 2. TAB başarısız")
                    return False
                
                log_essential("✅ Arduino ile 2 kere TAB basıldı - şimdi ENTER basılacak")
                
            else:
                # Normal senaryo - doğru şifreyi direkt yaz
                if not global_arduino_typer.type_password(random_password, use_profile=False):
                    log_error("Arduino 2. şifre yazma başarısız")
                    return False
                    
                log_essential(f"✅ Arduino ile 2. şifre yazıldı: {random_password}")
            
            # Yazım süresi hesapla
            typing_end_time = time.time()
            total_typing_time = typing_end_time - typing_start_time
            typing_speed_wpm = (len(random_password) * 2) / (total_typing_time / 60 * 5)  # WPM hesabı
            
            # 2. şifre girişi sonrası düşünme - bu daha kritik çünkü ENTER'a basacak
            final_thinking = random.random() < 0.45  # %45 ihtimalle final düşünsün
            
            if final_thinking:
                # Final düşünme süreleri - daha çeşitli çünkü daha kritik
                final_thinking_patterns = [
                    (0.5, 1.0),    # Kısa son kontrol
                    (0.7, 1.4),    # Normal son kontrol
                    (1.0, 2.0),    # Uzun son kontrol
                    (1.2, 2.5),    # Çok dikkatli kontrol
                    (0.3, 0.7),    # Hızlı kontrol
                    (1.5, 3.2),    # Ultra dikkatli (nadir)
                    (0.8, 1.8),    # Orta dikkat
                    (0.4, 1.2),    # Değişken kontrol
                    (2.0, 4.5),    # Aşırı dikkatli (çok nadir)
                    (0.2, 0.5),    # Mini kontrol
                    (0.6, 1.6),    # Dengeli kontrol
                ]
                
                weights = [4, 4, 3, 2, 3, 0.5, 3, 3, 0.2, 2, 4]
                min_final, max_final = random.choices(final_thinking_patterns, weights=weights)[0]
                
                final_thinking_time = random.uniform(min_final, max_final)
                
                # Final düşünme için profil etkisi daha güçlü
                if selected_profile and hasattr(global_arduino_typer, 'profiles'):
                    if selected_profile in global_arduino_typer.profiles:
                        profile_data = global_arduino_typer.profiles[selected_profile]
                        
                        # Mükemmeliyetçi profiller çok daha fazla kontrol eder
                        if hasattr(profile_data, 'accuracy') and profile_data.accuracy > 0.95:
                            final_thinking_time *= random.uniform(1.4, 2.2)
                        # Tereddütlü profiller final'de çok düşünür
                        elif hasattr(profile_data, 'hesitation_rate') and profile_data.hesitation_rate > 0.7:
                            final_thinking_time *= random.uniform(1.5, 2.3)
                        # Özgüvenli profiller hızlı karar verir
                        elif hasattr(profile_data, 'confidence') and profile_data.confidence > 0.85:
                            final_thinking_time *= random.uniform(0.6, 0.9)
                        # Yavaş yazanlar çok daha dikkatli
                        elif hasattr(profile_data, 'base_wpm') and profile_data.base_wpm < 25:
                            final_thinking_time *= random.uniform(1.3, 1.9)
                
                log_essential(f"🧠 Final düşünme/kontrol: {final_thinking_time:.1f}s")
                time.sleep(final_thinking_time)
            else:
                log_essential("⚡ Final düşünme atlandı - direkt ENTER")
                # Düşünmeyenlerin de çok kısa bir beklemesi
                time.sleep(random.uniform(0.15, 0.35))
            
            # Son ENTER tuşuna bas - artık değişken bekleme dahili
            if not arduino_press_enter():  # Artık çok değişken bekleme süreleri dahili
                log_error("Arduino ENTER basma başarısız")
                return False
            
        except Exception as e:
            log_error(f"Arduino şifre yazma hatası: {e}")
            return False
        
        # Şifre oluşturma işlemi tamamlandıktan sonra sayfanın yüklenmesini bekle
        time.sleep(random.uniform(3, 6))
        
        
        # URL kontrolü - Telefon onayı var mı?
        current_url = driver.current_url
        
        if "startmtsmsidv" in current_url or "phone" in current_url.lower():
            log_essential("📱 SMS onay tespit edildi.")
            
            # SMS'e düşen hesap istatistiklerini kaydet
            if 'selected_profile' in locals() and 'typing_speed_wpm' in locals():
                error_rate = global_arduino_typer.current_profile.get('error_rate', 3.0) if global_arduino_typer.current_profile else 3.0
                log_failed_account_stats(
                    profile_name=selected_profile,
                    typing_speed=typing_speed_wpm,
                    error_rate=error_rate,
                    password=random_password,
                    failure_reason="SMS_VERIFICATION"
                )
            
            with stats_lock:
                verification_count += 1
            update_stats_line()
            return False
        elif "error" in current_url.lower():
            log_error("URL'de error tespit edildi")
            return False

        recovery_email = None
        gmail_address = None
        
        try:
            # Recovery email alanını ara
            recovery_input = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, 'input[id="recoveryEmailId"], input[id*="recovery"], input[type="email"]'))
            )
            
            # Random recovery email
            random_string = ''.join(random.choices(string.ascii_lowercase + string.digits, k=12))
            recovery_email = f"{random_string}@hotmail.com"
            
            # Recovery email'i hızlı yaz (insansı yazma gereksiz)
            recovery_input.click()  # Focus
            time.sleep(0.2)
            recovery_input.clear()
            recovery_input.send_keys(recovery_email)
            
            time.sleep(random.randint(500, 1000) / 1000.0)  # 0.5-1 saniye
            
            # Sonraki butonuna bas
            next_selectors = [
                "//button[contains(text(), 'Sonraki')]",
                "//button[contains(text(), 'Next')]", 
                "//input[@value='Sonraki']",
                "//input[@value='Next']",
                "button[type='submit']",
                "input[type='submit']",
                "button[jsname]",
                "//span[contains(text(), 'Sonraki')]/parent::button",
                "//div[contains(text(), 'Sonraki')]/parent::button"
            ]
            
            next_clicked = False
            for selector in next_selectors:
                try:
                    if selector.startswith('//'):
                        # XPath kullan
                        next_button = driver.find_element(By.XPATH, selector)
                    else:
                        next_button = driver.find_element(By.CSS_SELECTOR, selector)
                    
                    if next_button.is_displayed() and next_button.is_enabled():
                        next_button.click()
                        log_essential("✅ İlk Sonraki butonuna basıldı")
                        next_clicked = True
                        break
                except Exception as e:
                    continue
            
            if not next_clicked:
                # Arduino ile Enter tuşu bas
                arduino_press_enter()
                pass  # Enter ile devam edildi
            
            # Gmail adresini al - Daha uzun bekleme
            time.sleep(random.randint(4000, 6000) / 1000.0)  # 4-6 saniye
            
            try:
                email_element = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, '[data-email]'))
                )
                gmail_address = email_element.get_attribute('data-email')
                pass  # Gmail adresi bulundu
            except:
                # Alternatif selectors dene
                alt_selectors = [
                    '[data-email]',
                    'div[data-email]', 
                    'span[data-email]',
                    'input[data-email]'
                ]
                
                for selector in alt_selectors:
                    try:
                        elements = driver.find_elements(By.CSS_SELECTOR, selector)
                        if elements:
                            gmail_address = elements[0].get_attribute('data-email')
                            if gmail_address:
                                pass  # Gmail adresi bulundu
                                break
                    except:
                        continue
                
                # Hala bulunamadıysa page source'dan ara
                if not gmail_address:
                    try:
                        page_source = driver.page_source
                        if "@gmail.com" in page_source:
                            import re
                            emails = re.findall(r'[\w\.-]+@gmail\.com', page_source)
                            if emails:
                                gmail_address = emails[0]
                                pass  # Gmail adresi page source'dan bulundu
                    except:
                        pass
            
            if not gmail_address:
                log_error("Gmail adresi bulunamadı")
                return False
            
            log_essential("📧 Recovery email alındı.")
            
            # Gmail adresi bulunduktan sonra - Sonraki butonuna bas
            time.sleep(random.randint(500, 1000) / 1000.0)  # 0.5-1 saniye bekle
            
            # Sonraki butonunu ara ve bas
            next_clicked = False
            next_selectors = [
                "//button[contains(text(), 'Next')]",
                "//button[contains(text(), 'Sonraki')]",
                "//input[@value='Next']",
                "//input[@value='Sonraki']",
                "button[type='submit']",
                "input[type='submit']",
                "button[jsname]",
                "//span[contains(text(), 'Next')]/parent::button",
                "//span[contains(text(), 'Sonraki')]/parent::button"
            ]
            
            for selector in next_selectors:
                try:
                    if selector.startswith('//'):
                        # XPath kullan
                        next_button = driver.find_element(By.XPATH, selector)
                    else:
                        next_button = driver.find_element(By.CSS_SELECTOR, selector)
                    
                    if next_button.is_displayed() and next_button.is_enabled():
                        next_button.click()
                        log_essential("✅ İkinci Sonraki butonuna basıldı")
                        next_clicked = True
                        break
                except Exception as e:
                    continue
            
            if not next_clicked:
                # Arduino ile Enter tuşu bas
                arduino_press_enter()
            
            # İkinci sayfa - Sonraki butonuna bas
            time.sleep(random.randint(1000, 2000) / 1000.0)  # Daha uzun bekleme
            
            # Sonraki butonunu tekrar ara
            try:
                next_selectors = [
                    "//button[contains(text(), 'Next')]",
                    "//button[contains(text(), 'Sonraki')]",
                    "//input[@value='Next']",
                    "//input[@value='Sonraki']",
                    "button[type='submit']",
                    "input[type='submit']",
                    "//span[contains(text(), 'Next')]/parent::button",
                    "//span[contains(text(), 'Sonraki')]/parent::button"
                ]
                
                third_next_clicked = False
                for selector in next_selectors:
                    try:
                        if selector.startswith('//'):
                            # XPath kullan
                            next_button = driver.find_element(By.XPATH, selector)
                        else:
                            next_button = driver.find_element(By.CSS_SELECTOR, selector)
                        
                        if next_button.is_displayed() and next_button.is_enabled():
                            next_button.click()
                            log_essential("✅ Üçüncü Sonraki butonuna basıldı")
                            third_next_clicked = True
                            break
                    except Exception as e:
                        continue
                
                if not third_next_clicked:
                    # Arduino ile Enter tuşu bas
                    log_essential("🎯 Üçüncü Sonraki bulunamadı - Arduino Enter ile devam")
                    arduino_press_enter()
                    
            except Exception as e:
                log_error(f"Üçüncü sayfa Sonraki buton hatası: {e}")
            
            # Üçüncü sayfa - Kabul ediyorum
            time.sleep(random.randint(1000, 2000) / 1000.0)
            
            # Sayfayı aşağı kaydır
            try:
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
                time.sleep(random.randint(1000, 2000) / 1000.0)
            except:
                pass
            
            # "Kabul ediyorum" butonunu basit şekilde ara ve bas
            
            # Sayfayı aşağı kaydır (buton altta olabilir)
            try:
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
                time.sleep(1)
            except:
                pass
            
            accept_clicked = False
            
            # AGRESİF XPath ile tam metin eşleşmesi
            agressive_xpaths = [
                '//*[text()="Kabul ediyorum"]',

            ]
            for xpath in agressive_xpaths:
                try:
                    elements = driver.find_elements(By.XPATH, xpath)
                    for element in elements:
                        if element.is_displayed() and element.is_enabled():
                            element.click()
                            accept_clicked = True
                            break
                    if accept_clicked:
                        break
                except Exception as e:
                    continue
            
            # CSS Selector ile yedek
            if not accept_clicked:
                try:
                    submit_buttons = driver.find_elements(By.CSS_SELECTOR, 'button[type="submit"], input[type="submit"]')
                    for button in submit_buttons:
                        if button.is_displayed() and button.is_enabled():
                            button.click()
                            accept_clicked = True
                            break
                except:
                    pass
            
            if accept_clicked:
                log_essential("✅ Kabul butonu başarıyla basıldı!")
                time.sleep(3)
            
            time.sleep(3)
            
            # 1. Önce hesap bilgilerini veritabanına kaydet (cookie'siz)
            log_essential("💾 Hesap bilgileri kaydediliyor...")
            save_success = save_account_to_s20(gmail_address, random_password, recovery_email)
            
            if not save_success:
                log_error("Veritabanına kaydetme başarısız")
                return False
            
            log_essential(f"✅ Hesap kaydedildi: {gmail_address}:{random_password}:{recovery_email}")
            
            # Cookie işlemi seçeneğe bağlı olarak yap
            if enable_cookies:
                log_essential("🍪 Cookie işlemi başlatılıyor...")
                
                # 2. Tüm cookie'leri temizle
                clear_all_cookies(driver)
                
                # 3. Google'a giriş yap
                login_success = login_to_google(driver, gmail_address, random_password)
                
                if not login_success:
                    log_error("Google'a giriş başarısız")
                    # Hesap kaydedildi ama giriş başarısız - yine de başarılı sayalım
                    with stats_lock:
                        successful_accounts += 1
                    update_stats_line()
                    return True
                
                # 4. Google'dan cookie'leri al
                google_cookies_json = get_all_cookies_json(driver)
                
                # 5. Cookie'leri veritabanına güncelle
                if google_cookies_json:
                    cookie_update_success = update_account_cookies(gmail_address, google_cookies_json)
                    if cookie_update_success:
                        log_essential("🍪 Cookie'ler veritabanına güncellendi")
                    else:
                        log_error("Cookie güncelleme başarısız")
                else:
                    log_error("Google cookie'leri alınamadı - veritabanı güncellenmedi")
            else:
                log_essential("🚫 Cookie işlemi atlandı (kullanıcı tercihi)")
            
            # İstatistik kaydet (başarılı hesap)
            error_rate = global_arduino_typer.current_profile.get('error_rate', 2.0) if global_arduino_typer.current_profile else 2.0
            log_successful_account_stats(
                profile_name=selected_profile,
                typing_speed=typing_speed_wpm,
                error_rate=error_rate,
                password=random_password,
                gmail=gmail_address,
                recovery_email=recovery_email
            )
            
            # Başarılı hesap
            with stats_lock:
                successful_accounts += 1
            update_stats_line()
            
            log_essential(f"🎉 Hesap başarıyla tamamlandı! > {gmail_address}:{random_password}:{recovery_email}")
            
            return True
                
        except TimeoutException:
            log_essential("📱 SMS onay tespit edildi.")
            with stats_lock:
                verification_count += 1
            update_stats_line()
            return False
        
    except Exception as e:
        log_error(f"İşlem hatası: {e}")
        with stats_lock:
            other_errors += 1
        return False
    
    finally:
        # Güçlendirilmiş temizlik
        if driver:
            force_quit_driver(driver)
        
        if temp_dir:
            force_cleanup_temp(temp_dir)
        
        # Garbage collection zorla
        gc.collect()

def worker_thread(thread_id, use_proxy, headless=False, enable_cookies=True, ip_mode_name="MOBİL IP"):
    """Worker thread fonksiyonu - IP moduna göre çalışır"""
    
    if use_proxy:
        # Proxy modunda: Her thread bağımsız, sürekli çalışır
        while True:
            try:
                result = process_single_account(use_proxy, headless, enable_cookies)
                # Sonuç ne olursa olsun devam et (bağımsız mod)
                time.sleep(1)  # Kısa bekleme
            except Exception as e:
                log_error(f"Thread {thread_id} hatası: {e}")
                time.sleep(2)  # Hata durumunda biraz daha bekle
    else:
        # Normal mod: Tek işlem yapıp çık
        try:
            result = process_single_account(use_proxy, headless, enable_cookies)
            return result
        except Exception as e:
            log_error(f"Thread {thread_id} hatası: {e}")
            return False


def main():
    """Ana fonksiyon"""
    global start_time_global
    
    print_header("FIREFOX SELENIUM GMAIL HESAP OLUŞTURMA SİSTEMİ")
    print_info("🚀 Selenium ile dinamik yazım hızı sistemi")
    
    # Config kontrolü
    config = load_config()
    if not config:
        print_error("config.json dosyası bulunamadı!")
        return
    
    # Veritabanı bağlantısını test et
    print_info("Veritabanı bağlantısı test ediliyor...")
    test_connection = get_database_connection()
    if not test_connection:
        print_error("Veritabanı bağlantısı başarısız!")
        return
    else:
        test_connection.close()
        print_success("Veritabanı bağlantısı başarılı!")
    
    # IP modu seçimi
    print_header("🌐 IP DEĞİŞTİRME MODU SEÇİMİ")
    print_info("1. 🔗 Proxy - Proxy listesinden rastgele seçim")
    print_info("2. 📱 Mobil IP - Android cihazda uçak modu ile IP değiştirme")
    print_info("3. 🏠 Modem IP - Modem arayüzüne girip restart ile IP değiştirme")
    print_info("4. 🚀 Direkt Bağlantı - Hiçbir işlem yapmadan direkt başlat")
    
    modem_type = None  # Modem tipi değişkeni
    
    while True:
        ip_mode = input("🌐 Hangi IP modunu kullanmak istiyorsunuz? (1/2/3/4): ").strip()
        
        if ip_mode == "1":
            # Proxy modu
            use_proxy = True
            ip_mode_name = "PROXY"
            
            # Proxy dosyasını kontrol et
            proxies = load_proxies()
            if not proxies:
                print_error("proxyler.txt dosyasında proxy bulunamadı!")
                print_info("Format: ip:port:username:password (her satırda bir proxy)")
                return
            else:
                # Proxy istatistikleri
                auth_proxies = sum(1 for p in proxies if p.get('has_auth', False))
                no_auth_proxies = len(proxies) - auth_proxies
                
                print_success(f"✅ {len(proxies)} proxy yüklendi!")
                print_info(f"   🔐 Authentication'lı: {auth_proxies}")
                print_info(f"   🔓 Authentication'sız: {no_auth_proxies}")
                print_info(f"   🔌 Format: ip:port veya ip:port:user:pass")
                print_info(f"   🧪 Her proxy kullanımdan önce test edilecek")
            break
            
        elif ip_mode == "2":
            # Mobil IP modu
            use_proxy = False
            ip_mode_name = "MOBİL IP"
            print_info("📱 Mobil IP modu seçildi - Uçak modu ile IP değiştirme aktif olacak")
            print_info(f"🎯 Hedef Android cihaz: {TARGET_DEVICE}")
            break
            
        elif ip_mode == "3":
            # Modem IP modu
            use_proxy = False
            ip_mode_name = "MODEM IP"
            print_info("🏠 Modem IP modu seçildi")
            
            # Modem tipi seçimi
            print_header("📡 MODEM TİPİ SEÇİMİ")
            print_info("1. 🌐 Normal Modem (ZTE)")
            print_info("2. 📦 Superbox Modem")
            
            while True:
                modem_choice = input("Hangi modem tipini kullanıyorsunuz? (1/2): ").strip()
                
                if modem_choice == "1":
                    modem_type = "ZTE"
                    print_success("✅ ZTE modem seçildi")
                    print_info("🔧 ZTE modem arayüzü: http://192.168.1.1")
                    print_info("👤 Kullanıcı adı: admin")
                    print_info("🔑 Şifre: 814571eNs.")
                    break
                    
                elif modem_choice == "2":
                    modem_type = "SUPERBOX"
                    print_success("✅ Superbox modem seçildi")
                    print_info("📦 Superbox modem arayüzü: http://192.168.1.1")
                    print_info("👤 Kullanıcı adı: admin")
                    print_info("🔑 Şifre: superonline")
                    break
                    
                else:
                    print_warning("Lütfen 1 veya 2 girin!")
            
            break
            
        elif ip_mode == "4":
            # Direkt Bağlantı modu
            use_proxy = False
            ip_mode_name = "DİREKT BAĞLANTI"
            print_success("🚀 Direkt Bağlantı modu seçildi")
            print_info("⚡ Hiçbir IP değiştirme işlemi yapılmayacak")
            print_info("🔄 Threadler direkt çalışacak ve bitecek")
            break
            
        else:
            print_warning("Lütfen 1, 2, 3 veya 4 girin!")
    
    # Headless mod sorusu
    while True:
        headless_input = input("👻 Headless modda çalışsın mı? (e/h): ").lower().strip()
        if headless_input in ['e', 'evet', 'yes', 'y']:
            headless_mode = True
            print_success("👻 Headless mod aktif - Tarayıcı görünmez olacak")
            break
        elif headless_input in ['h', 'hayır', 'no', 'n']:
            headless_mode = False
            print_success("🕰️ Normal mod aktif - Tarayıcı görünecek")
            break
        else:
            print_warning("Lütfen 'e' (evet) veya 'h' (hayır) girin!")
    
    # Cookie alma seçeneği
    enable_cookies = False
    while True:
        cookie_choice = input("🍪 Cookie'leri alıp kaydetmek istiyor musunuz? (e/h): ").lower()
        if cookie_choice in ['e', 'evet', 'y', 'yes']:
            enable_cookies = True
            print_success("🍪 Cookie'ler alınacak ve kaydedilecek")
            break
        elif cookie_choice in ['h', 'hayır', 'n', 'no']:
            enable_cookies = False
            print_info("🍪 Cookie'ler alınmayacak - sadece hesap bilgileri kaydedilecek")
            break
        else:
            print_warning("Lütfen 'e' veya 'h' girin!")
    
    # Thread sayısını al
    while True:
        try:
            thread_input = input("🔢 Kaç thread ile çalışmak istiyorsunuz? (1-20): ")
            thread_count = int(thread_input)
            if 1 <= thread_count <= 20:
                break
            else:
                print_warning("Lütfen 1-20 arasında bir sayı girin!")
        except ValueError:
            print_warning("Lütfen geçerli bir sayı girin!")
    
    print_success(f"🚀 {thread_count} thread ile sistem başlıyor...")
    print_warning("CTRL+C ile durdurmak için...")
    
    # Arduino'yu hemen başlangıçta başlat
    if not initialize_arduino_on_startup():
        print_error("Arduino bağlantısı kurulamadı - program durduruluyor!")
        return
    
    # Sistem temizlik thread'ini başlat
    cleaner_thread = threading.Thread(target=system_cleaner_thread, daemon=True)
    cleaner_thread.start()
    
    # İlk temp klasör durumunu göster
    initial_temp_size = get_temp_folder_size()
    if initial_temp_size > 0:
        print_info(f"🗂️ Başlangıç temp klasör boyutu: {initial_temp_size:.1f}GB")
    
    cycle_count = 0
    start_time_global = time.time()
    
    try:
        if use_proxy:
            # Proxy modunda: Bağımsız threadler, döngü yok
            print_header(f"{ip_mode_name} MOD - {thread_count} BAĞIMSIZ PARALEL THREAD")
            print_info("🔄 Proxy modunda her thread bağımsız çalışır")
            print_info("⚡ Threadler diğerlerini beklemez, anında yeni hesaba geçer")
            print_info("🌐 Her thread kendi proxy'sini kullanır")
            
            # İstatistik güncelleyici thread
            def stats_updater():
                while True:
                    time.sleep(5)  # Her 5 saniyede bir güncelle
                    update_stats_line()
            
            stats_thread = threading.Thread(target=stats_updater, daemon=True)
            stats_thread.start()
            
            # Thread'leri başlat (bağımsız)
            threads = []
            for i in range(thread_count):
                thread = threading.Thread(
                    target=worker_thread, 
                    args=(i+1, use_proxy, headless_mode, enable_cookies, ip_mode_name),
                    daemon=True
                )
                thread.start()
                threads.append(thread)
            
            # Ana thread'i canlı tut
            while True:
                time.sleep(1)
                
        else:
            # Mobil IP, Modem IP veya Direkt Bağlantı modu
            if ip_mode_name == "DİREKT BAĞLANTI":
                # Direkt Bağlantı modu: Sadece threadleri çalıştır, döngü yok
                print_header(f"{ip_mode_name} - {thread_count} PARALEL THREAD")
                print_info("🚀 IP değiştirme yapılmayacak")
                print_info("⚡ Threadler direkt çalışacak ve bitecek")
                
                # İstatistik güncelleyici thread
                def stats_updater():
                    while True:
                        time.sleep(5)
                        update_stats_line()
                
                stats_thread = threading.Thread(target=stats_updater, daemon=True)
                stats_thread.start()
                
                log_essential(f"🚀 {thread_count} thread başlatılıyor...")
                
                # Thread'leri başlat
                threads = []
                for i in range(thread_count):
                    thread = threading.Thread(
                        target=worker_thread, 
                        args=(i+1, False, headless_mode, enable_cookies, ip_mode_name),
                        daemon=True
                    )
                    thread.start()
                    threads.append(thread)
                
                # Tüm thread'lerin bitmesini bekle
                for thread in threads:
                    thread.join()
                
                print_success(f"✅ TÜM THREADLER TAMAMLANDI!")
                
            elif ip_mode_name == "MOBİL IP":
                print_header(f"{ip_mode_name} - {thread_count} SENKRON PARALEL THREAD")
                print_info("📱 Her döngüden önce Android cihazda uçak modu ile IP değiştirilir")
                print_info("⏳ Tüm threadler birbirini bekler, birlikte döngü yapar")
                print_info(f"🎯 Hedef Android cihaz: {TARGET_DEVICE}")
                
                # İlk ADB kontrolü
                devices = get_adb_devices()
                if not devices:
                    print_error("❌ Hiç ADB cihazı bulunamadı!")
                    print_info("💡 Android Studio SDK kurulumu ve USB debugging kontrol edin")
                    return
                elif TARGET_DEVICE not in devices:
                    print_error(f"❌ Hedef cihaz bulunamadı: {TARGET_DEVICE}")
                    print_info(f"📱 Bağlı cihazlar: {', '.join(devices)}")
                    print_info("💡 Hedef cihaz ID'sini kodda güncellemeyi unutmayın")
                    return
                else:
                    print_success(f"✅ Hedef cihaz bulundu: {TARGET_DEVICE}")
                
                while True:  # Sonsuz döngü
                    cycle_count += 1
                    
                    print_header(f"DÖNGÜ {cycle_count} - {ip_mode_name} + {thread_count} PARALEL THREAD")
                    
                    # Her döngüden önce uçak modu ile IP değiştir
                    log_essential("🔄 Döngü başlıyor - IP değiştirme işlemi...")
                    airplane_success = airplane_mode_cycle()
                    
                    if not airplane_success:
                        print_error("❌ Uçak modu işlemi başarısız - 30 saniye beklenip tekrar denenecek")
                        time.sleep(30)
                        continue
                    
                    log_essential(f"🚀 Döngü {cycle_count} - {thread_count} thread başlatılıyor...")
                    
                    # Thread'leri başlat
                    threads = []
                    for i in range(thread_count):
                        thread = threading.Thread(
                            target=worker_thread, 
                            args=(i+1, use_proxy, headless_mode, enable_cookies, ip_mode_name),
                            daemon=True
                        )
                        thread.start()
                        threads.append(thread)
                    
                    # Tüm thread'lerin bitmesini bekle
                    for thread in threads:
                        thread.join()
                    
                    print_success(f"✅ DÖNGÜ {cycle_count} TAMAMLANDI!")
                    
                    
                    
            elif ip_mode_name == "MODEM IP":
                # Modem tipine göre bilgi göster
                if modem_type == "ZTE":
                    print_header(f"{ip_mode_name} (ZTE) - {thread_count} SENKRON PARALEL THREAD")
                    print_info("🏠 Her döngüden önce ZTE modem arayüzüne girip restart ile IP değiştirilir")
                    print_info("🔧 ZTE modem arayüzü: http://192.168.1.1")
                elif modem_type == "SUPERBOX":
                    print_header(f"{ip_mode_name} (SUPERBOX) - {thread_count} SENKRON PARALEL THREAD")
                    print_info("📦 Her döngüden önce Superbox modem arayüzüne girip restart ile IP değiştirilir")
                    print_info("📦 Superbox modem arayüzü: http://192.168.1.1")
                
                print_info("⏳ Tüm threadler birbirini bekler, birlikte döngü yapar")
                
                while True:  # Sonsuz döngü
                    cycle_count += 1
                    
                    print_header(f"DÖNGÜ {cycle_count} - {ip_mode_name} ({modem_type}) + {thread_count} PARALEL THREAD")
                    
                    # Modem tipine göre restart işlemi
                    if modem_type == "ZTE":
                        log_essential("🔄 Döngü başlıyor - ZTE modem restart işlemi...")
                        modem_success = restart_modem_sync()
                    elif modem_type == "SUPERBOX":
                        log_essential("🔄 Döngü başlıyor - Superbox modem restart işlemi...")
                        modem_success = restart_superbox_sync()
                    
                    if not modem_success:
                        print_error(f"❌ {modem_type} modem restart işlemi başarısız - 30 saniye beklenip tekrar denenecek")
                        time.sleep(30)
                        continue
                    
                    log_essential(f"🚀 Döngü {cycle_count} - {thread_count} thread başlatılıyor...")
                    
                    # Thread'leri başlat
                    threads = []
                    for i in range(thread_count):
                        thread = threading.Thread(
                            target=worker_thread, 
                            args=(i+1, use_proxy, headless_mode, enable_cookies, ip_mode_name),
                            daemon=True
                        )
                        thread.start()
                        threads.append(thread)
                    
                    # Tüm thread'lerin bitmesini bekle
                    for thread in threads:
                        thread.join()
                    
                    print_success(f"✅ DÖNGÜ {cycle_count} TAMAMLANDI!")
                    
                    # Döngüler arası kısa bekleme

    
    except KeyboardInterrupt:
        print_header("SİSTEM DURDURULUYOR")
        print_warning("CTRL+C algılandı - Sistem durduruluyor...")
        update_stats_line()
        print()  # Yeni satır
        print_success("Sistem güvenli şekilde durduruldu!")

if __name__ == '__main__':
    main()
