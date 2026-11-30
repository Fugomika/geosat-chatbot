"""Teks balasan tetap (SRS 3.1, UC-01, UC-06)."""

MENU = (
    "Saya dapat membantu informasi kapal Anda:\n"
    "1. Posisi kapal\n"
    "2. Cuaca di sekitar kapal\n"
    "3. Data sensor kapal\n"
    'Balas dengan nomor menu atau tulis pertanyaan, misalnya "posisi KM Bahari Jaya".'
)

UNKNOWN = "Maaf, saya belum memahami maksud pesan Anda.\n\n" + MENU

OUT_OF_SCOPE = (
    "Maaf, chatbot ini khusus untuk informasi posisi, cuaca, dan data sensor kapal Anda.\n\n"
    "GEOSAT (PT Geomatika Satelit Indonesia) menyediakan layanan pemantauan kapal berbasis satelit.\n"
    "Portal pemantauan kapal: https://geotraking.com\n"
    "Informasi produk, pembelian, dan kontak tim GEOSAT: https://linktr.ee/geosat"
)

NOT_TEXT = "Maaf, saat ini hanya pesan teks yang didukung.\n\n" + MENU

UNREGISTERED = (
    "Maaf, nomor WhatsApp Anda belum terdaftar pada akun aplikasi GEOSAT. "
    "Silakan hubungi tim GEOSAT untuk mendaftarkan nomor Anda."
)

NO_SENSOR_VESSELS = (
    "Belum ada kapal Anda yang perangkatnya mengirimkan data sensor. "
    "Anda tetap dapat menanyakan posisi atau cuaca di sekitar kapal."
)

NO_VESSELS = "Belum ada kapal yang terhubung dengan akun Anda. Silakan hubungi tim GEOSAT."

RATE_LIMITED = "Batas jumlah permintaan tercapai. Silakan coba kembali beberapa saat lagi."

GEOSAT_DOWN = (
    "Maaf, layanan sedang mengalami gangguan sehingga permintaan Anda belum dapat diproses. "
    "Silakan coba kembali beberapa saat lagi."
)

LLM_DOWN = "Maaf, permintaan Anda belum dapat diproses saat ini. Silakan pilih jenis informasi:\n\n" + MENU

INTERNAL_ERROR = "Maaf, permintaan Anda belum dapat diproses. Silakan coba kembali beberapa saat lagi."


TG_ASK_CONTACT = (
    "Halo! Supaya Anda hanya melihat kapal milik Anda, bagikan nomor telepon yang terdaftar di akun "
    "aplikasi GEOSAT dengan menekan tombol di bawah."
)

TG_CONTACT_NOT_OWN = "Mohon bagikan nomor telepon Anda sendiri melalui tombol di bawah, bukan kontak orang lain."

TG_LINKED = "Nomor Anda sudah terhubung."


def menu_with_vessels(vessels: list[dict], greeting: bool = False) -> str:
    """Menu + daftar kapal client, supaya contoh di menu memakai nama kapal miliknya sendiri."""
    names = [v["name"] for v in vessels]
    menu = MENU.replace("KM Bahari Jaya", names[0]) + "\n\nKapal Anda: " + ", ".join(names) + "."
    return "Halo! " + menu if greeting else menu


def vessel_list(vessels: list[dict]) -> str:
    lines = "\n".join(f"{i}. {v['name']}" for i, v in enumerate(vessels, 1))
    return (
        f"Anda memiliki {len(vessels)} kapal terdaftar:\n{lines}\n\n"
        f'Tanyakan posisi, cuaca, atau sensor kapal, misalnya "posisi {vessels[0]['name']}".'
    )


def vessel_not_found(name: str) -> str:
    return f'Kapal "{name}" tidak ditemukan pada akun Anda.'


def vessel_picker(vessels: list[dict]) -> str:
    lines = [f"{i}. {v['name']}" for i, v in enumerate(vessels, 1)]
    return (
        f"Anda memiliki {len(vessels)} kapal. Pilih kapal yang dimaksud:\n"
        + "\n".join(lines)
        + "\nBalas dengan nomor kapal."
    )
