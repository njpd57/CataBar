"""CataGreet: greeter de LightDM estilo macOS Catalina para CataDesk.

Corre como usuario lightdm, en X11, antes de cualquier sesión. Se instala en
/usr/local/share/catadesk/catagreet con scripts/install-greeter.sh: lightdm no
puede leer /home, así que no puede importar nada del resto de CataDesk.
"""
