blueprints = custom_target('blueprints',
  input: files(
    'ui/expense_dialog.blp',
    'ui/payment_dialog.blp',
    'ui/shortcuts-dialog.blp',
    'ui/trip_dialog.blp',
    'ui/window.blp',
  ),
  output: [
    'expense_dialog.ui',
    'payment_dialog.ui',
    'shortcuts-dialog.ui',
    'trip_dialog.ui',
    'window.ui',
  ],
  command: [
    find_program('blueprint-compiler'), 'batch-compile',
    '@OUTDIR@', '@CURRENT_SOURCE_DIR@/ui', '@INPUT@',
  ],
)

gnome.compile_resources('trippurse', 'trippurse.gresource.xml',
  gresource_bundle: true,
  install: true,
  install_dir: pkgdatadir,
  source_dir: [meson.current_build_dir(), meson.project_source_root() / 'data'],
  dependencies: blueprints,
)

configure_file(
  input: 'trip-purse.in',
  output: 'trip-purse',
  configuration: {
    'PYTHON': python.full_path(),
    'VERSION': meson.project_version(),
    'localedir': get_option('prefix') / get_option('localedir'),
    'pkgdatadir': pkgdatadir,
  },
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'rwxr-xr-x',
)

install_data(
  '__init__.py',
  'expense_dialog.py',
  'main.py',
  'payment_dialog.py',
  'report.py',
  'trip_dialog.py',
  'widgets.py',
  'window.py',
  install_dir: pkgdatadir / 'trippurse',
)

install_data(
  'core/__init__.py',
  'core/currencies.py',
  'core/money.py',
  'core/rates.py',
  'core/splits.py',
  'core/store.py',
  install_dir: pkgdatadir / 'trippurse' / 'core',
)
