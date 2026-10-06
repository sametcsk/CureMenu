"""Günlük beslenme bütçesi (Görev 23a): deterministik, LLM'siz.

Her sayı kayıtlı kaynaktan (profil formülü, sınır tablosu, doğrulanmış tarif) gelir; bilinmeyen değer
"bilinmiyor" kalır, asla 0 sayılmaz. Her değişiklik ÖNERİDİR: kullanıcı onaylamadan plan değişmez.
Bütçe aşımı yalnız bilgidir; ertesi güne telafi/kısıtlama yoktur.
"""
