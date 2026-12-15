#!/bin/sh
# Make .flatpak bundles without the GNOME SDK. The app is pure Python, so the
# same files work on every architecture. Needs meson, blueprint-compiler and
# flatpak. Normally, use flatpak-builder with the manifest instead.
set -e
cd "$(dirname "$0")"
id=io.github.woidboy.TripPurse
work=$(mktemp -d)
echo "Working in $work (you can remove it afterwards)"
if [ -z "$STAGED" ]; then
  meson setup "$work/build" --prefix=/app
  DESTDIR="$work/staged" meson install -C "$work/build"
  STAGED=$work/staged/app
fi
for arch in x86_64 aarch64; do
  app=$work/$arch
  mkdir -p "$app/files" "$app/var"
  cp -r "$STAGED/." "$app/files/"
  # The launcher must use the runtime's Python, not the one found here.
  sed -i '1s|.*|#!/usr/bin/python3|' "$app/files/bin/trip-purse"
  glib-compile-schemas --strict "$app/files/share/glib-2.0/schemas"
  printf '[Application]\nname=%s\nruntime=org.gnome.Platform/%s/51\nsdk=org.gnome.Sdk/%s/51\n' \
    $id $arch $arch > "$app/metadata"
  flatpak build-finish "$app" --command=trip-purse --share=ipc \
    --share=network --socket=fallback-x11 --socket=wayland --device=dri
  flatpak build-export --arch=$arch "$work/repo" "$app"
  flatpak build-bundle --arch=$arch \
    --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
    "$work/repo" "trip-purse-$arch.flatpak" $id
done
