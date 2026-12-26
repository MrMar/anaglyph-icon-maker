# Keep the package version file without probing system libraries.
from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("cairosvg")
