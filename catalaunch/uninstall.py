"""Desinstalar apps desde el Launchpad (modo de edición, con los iconos moviéndose).

Como en macOS, la ✕ solo aparece en las apps que se pueden quitar limpiamente:
- Flatpak (`flatpak uninstall <id>`);
- apps de un paquete RPM cuyo .desktop está en /usr/share/applications
  (`sudo dnf remove <paquete>`), salvo piezas del escritorio (PROTECTED).
Nunca se borra nada directamente: se abre una terminal con el comando, que
muestra lo que va a quitar y pide confirmación (y la contraseña, con dnf).
"""

import os
import shlex

from gi.repository import Gio, GLib

SYSTEM_APPS = "/usr/share/applications/"
# Paquetes del escritorio: sin ✕, aunque dnf permitiría quitarlos.
PROTECTED_PREFIXES = ("xfce", "xfwm", "xfdesktop", "thunar", "Thunar", "kwin", "plasma",
                      "kf6", "kscreen", "kde-", "gnome-shell", "gtk", "glib", "dnf",
                      "rpm", "systemd", "NetworkManager", "pipewire", "pulseaudio",
                      "polkit", "lightdm", "mesa", "xorg", "fedora-", "toshy",
                      # Herramientas del sistema y piezas de la sesión XFCE
                      # (rofi es su Launchpad y plank su dock).
                      "rofi", "plank", "pavucontrol", "blueman", "firewall",
                      "nm-connection-editor", "network-manager", "gnome-abrt", "abrt",
                      "im-chooser", "system-config", "seahorse", "setroubleshoot",
                      "gnome-disk", "xdg-", "xterm")
TERMINALS = (["xfce4-terminal", "--title", "{title}", "-x"],
             ["konsole", "-p", "tabtitle={title}", "-e"],
             ["xterm", "-T", "{title}", "-e"])


def _protected(pkg):
    return pkg.startswith(PROTECTED_PREFIXES)


def find_removable(infos, done):
    """Llama a done({app_id: ("flatpak", id) | ("rpm", paquete)}) sin bloquear."""
    out = {}
    rpm_files = {}
    for app_id, info in infos.items():
        flatpak = info.get_string("X-Flatpak")
        if flatpak:
            out[app_id] = ("flatpak", flatpak)
            continue
        path = info.get_filename() or ""
        if path.startswith(SYSTEM_APPS) and os.path.exists(path):
            rpm_files[path] = app_id
    files = list(rpm_files)
    if not files or GLib.find_program_in_path("rpm") is None:
        done(out)
        return
    try:
        proc = Gio.Subprocess.new(["rpm", "-qf", "--qf", "%{NAME}\n", *files],
                                  Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error:
        done(out)
        return

    def finished(p, res):
        try:
            _ok, stdout, _err = p.communicate_utf8_finish(res)
        except GLib.Error:
            stdout = ""
        # Una línea por archivo, en el mismo orden; los que no son de ningún
        # paquete dicen "file … is not owned by any package".
        lines = (stdout or "").splitlines()
        if len(lines) == len(files):
            for path, line in zip(files, lines):
                pkg = line.strip()
                if pkg and " " not in pkg and not _protected(pkg):
                    out[rpm_files[path]] = ("rpm", pkg)
        done(out)

    proc.communicate_utf8_async(None, None, finished)


def uninstall(name, how):
    """Abre una terminal que pide confirmación antes de quitar la app."""
    kind, target = how
    if kind == "flatpak":
        cmd = f"flatpak uninstall {shlex.quote(target)}"
    else:
        cmd = f"sudo dnf remove {shlex.quote(target)}"
    script = (f"echo {shlex.quote('Eliminar ' + name)}; echo; "
              f"echo {shlex.quote('$ ' + cmd)}; echo; {cmd}; echo; "
              "printf 'Pulsa Enter para cerrar. '; read _")
    title = f"Eliminar {name}"
    for argv in TERMINALS:
        if GLib.find_program_in_path(argv[0]):
            full = [a.replace("{title}", title) for a in argv] + ["sh", "-c", script]
            try:
                Gio.Subprocess.new(full, Gio.SubprocessFlags.NONE)
                return True
            except GLib.Error:
                continue
    return False
