# Railway Deployment Checklist

Railway platformunda veri kaybını önlemek ve sistemin kararlı çalışmasını sağlamak için aşağıdaki adımları mutlaka uygulayın. Bu adımlar sayesinde CureMenu tahlil, menü, CureBot ve profil geçmişiniz `/data` klasöründe güvende olacaktır.

## 1. Kalıcı Volume Ekleme Adımı
Railway projesinde uygulamanıza bir Volume ekleyin (örneğin `curemenu-data` adında). Bu, konteyner yeniden başlatıldığında verilerinizin silinmesini önleyecektir.

## 2. /data Mount Noktası
Oluşturduğunuz Volume'u uygulamanızın içine `/data` klasörüne mount edin. 
- Mount Path: `/data`

## 3. CUREMENU_DB_PATH Ayarı
Uygulamanın veritabanını bu volume içine yazması için ortam değişkenlerini (Environment Variables) güncelleyin.
- Değişken Adı: `CUREMENU_DB_PATH`
- Değeri: `/data/healmenu.db`

## 4. Tek Instance Sınırlaması
SQLite veritabanı eşzamanlı yazmalarda kilitlenme yaşayabileceği için uygulamanın **sadece tek bir instance (replica)** olarak çalıştığından emin olun. Ölçeklendirmeyi (scaling) her zaman 1 olarak tutun.
