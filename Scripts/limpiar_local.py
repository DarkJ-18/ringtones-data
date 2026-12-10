import os
import shutil
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_BASE = os.path.join(BASE_DIR, ".cache")


def clear_cache():
    freed = 0
    if not os.path.exists(CACHE_BASE):
        return 0
    for sub in ["raw_cache", "previews", "temp_downloads"]:
        sub_path = os.path.join(CACHE_BASE, sub)
        if os.path.exists(sub_path):
            for root, _, files in os.walk(sub_path):
                for fname in files:
                    fp = os.path.join(root, fname)
                    try:
                        freed += os.path.getsize(fp)
                    except OSError:
                        pass
            shutil.rmtree(sub_path, ignore_errors=True)
            os.makedirs(sub_path, exist_ok=True)
    return freed


def get_dirty_files():
    out = subprocess.check_output(
        ["git", "status", "--porcelain"],
        cwd=BASE_DIR,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    dirty = set()
    for line in out.splitlines():
        if len(line) >= 4:
            path = line[3:].strip().strip('"').replace("\\", "/")
            if " -> " in path:
                path = path.split(" -> ", 1)[1].strip('"')
            dirty.add(path)
    return dirty


def get_tracked_mp3s():
    out = subprocess.check_output(
        ["git", "ls-files", "*/audios/*.mp3"],
        cwd=BASE_DIR,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return [line.strip().replace("\\", "/") for line in out.splitlines() if line.strip()]


def main():
    print("=================================================")
    print(" LIMPIEZA SEGURA DE ARCHIVOS LOCALES")
    print("=================================================")

    # 1. Limpiar .cache
    cache_freed = clear_cache()
    print(f"[1/3] Caché temporal (.cache) liberada: {cache_freed / (1024 * 1024):.2f} MB")

    # 2. Verificar R2 (si está configurado) para no borrar audios que falten en R2
    r2_keys = None
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import subir_r2
        if subir_r2.is_r2_configured():
            print("[2/3] Verificando respaldo en Cloudflare R2...")
            r2_keys = set(subir_r2.list_bucket_objects().keys())
            print(f"      Objetos encontrados en R2: {len(r2_keys)}")
        else:
            print("[2/3] R2 no configurado; verificando únicamente respaldo en Git.")
    except Exception as e:
        print(f"[AVISO] No se pudo consultar R2 ({e}). Se usará verificación de Git.")

    dirty = get_dirty_files()
    tracked = get_tracked_mp3s()

    to_clean = []
    skipped_dirty = 0
    skipped_not_in_r2 = 0

    for rel_path in tracked:
        full_path = os.path.join(BASE_DIR, rel_path.replace("/", os.sep))
        if not os.path.exists(full_path):
            continue
        if rel_path in dirty:
            skipped_dirty += 1
            continue
        if r2_keys is not None and rel_path not in r2_keys:
            skipped_not_in_r2 += 1
            continue
        to_clean.append((rel_path, full_path))

    if not to_clean:
        print("[3/3] No hay archivos .mp3 locales pendientes de limpiar.")
        return

    # 3. Marcar --skip-worktree en Git por lotes (pasando rutas como argumentos) y eliminar de disco
    print(f"[3/3] Protegiendo en Git (skip-worktree) y limpiando {len(to_clean)} MP3 locales...")
    batch_size = 50
    mp3_freed = 0
    deleted_count = 0

    for i in range(0, len(to_clean), batch_size):
        batch = to_clean[i : i + batch_size]
        rel_list = [p[0] for p in batch]
        proc = subprocess.run(
            ["git", "update-index", "--skip-worktree", "--"] + rel_list,
            cwd=BASE_DIR,
            text=True,
            encoding="utf-8",
            capture_output=True,
        )
        if proc.returncode != 0:
            print(f"[ERROR] Falló git update-index: {proc.stderr}")
            sys.exit(1)

        for _, full_path in batch:
            try:
                size = os.path.getsize(full_path)
                os.remove(full_path)
                mp3_freed += size
                deleted_count += 1
            except OSError as e:
                print(f"[AVISO] No se pudo borrar {full_path}: {e}")

    total_mb = (cache_freed + mp3_freed) / (1024 * 1024)
    print("\n=================================================")
    print(" RESUMEN DE LIMPIEZA")
    print("=================================================")
    print(f" - MP3 eliminados localmente (intactos en Git/R2): {deleted_count}")
    if skipped_dirty:
        print(f" - Omitidos por tener cambios sin subir a Git:    {skipped_dirty}")
    if skipped_not_in_r2:
        print(f" - Omitidos por no encontrarse aún en R2:        {skipped_not_in_r2}")
    print(f" - Espacio en caché liberado:                      {cache_freed / (1024 * 1024):.2f} MB")
    print(f" - Espacio en MP3 liberado:                        {mp3_freed / (1024 * 1024):.2f} MB")
    print(f" - TOTAL LIBERADO:                                 {total_mb:.2f} MB ({total_mb / 1024:.2f} GB)")
    print("=================================================")


if __name__ == "__main__":
    main()
