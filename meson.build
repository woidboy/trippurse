project('trip-purse',
  version: '0.2.0',
  license: 'GPL-3.0-or-later',
  meson_version: '>= 1.0.0',
)

app_id = 'io.github.woidboy.TripPurse'
gnome = import('gnome')
i18n = import('i18n')
python = import('python').find_installation('python3')
pkgdatadir = get_option('prefix') / get_option('datadir') / 'trip-purse'


subdir('data')
subdir('src')
subdir('po')

test('core', python,
  args: ['-m', 'pytest', '-q', '-p', 'no:cacheprovider',
         meson.project_source_root() / 'tests'])

gnome.post_install(
  glib_compile_schemas: true,
  gtk_update_icon_cache: true,
  update_desktop_database: true,
)
