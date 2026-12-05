/*
 * catadesk-appmenu-watch: le cuenta a CataBar dónde está el menú global
 * (dbusmenu) de cada ventana Wayland nativa.
 *
 * Las apps (appmenu-gtk-module en GTK3, Qt con su integración de KDE) anuncian
 * el menú a KWin con el protocolo org_kde_kwin_appmenu. KWin no lo pasa a los
 * scripts ni por D-Bus, solo por org_kde_plasma_window_management. Este
 * programa se suscribe a ese protocolo y escribe una línea por cambio:
 *
 *     menu <uuid> <servicio> <ruta>
 *     gone <uuid>
 *
 * El uuid es el mismo que internalId en los scripts de KWin (sin llaves), así
 * que CataBar lo cruza con la ventana activa que le manda el bridge.
 *
 * Usa un dispatcher genérico (wl_proxy_add_dispatcher) en lugar de los
 * listeners generados: así no depende de cuántos eventos tenga la versión del
 * protocolo que traiga la distribución.
 */

#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <unistd.h>
#include <wayland-client.h>

#include "plasma-window-management-client-protocol.h"

#define MAX_VERSION 16

static struct org_kde_plasma_window_management *wm;

struct win {
    char uuid[64];
};

static void clean_uuid(const char *in, char *out, size_t n)
{
    size_t j = 0;
    for (size_t i = 0; in[i] && j + 1 < n; i++)
        if (in[i] != '{' && in[i] != '}')
            out[j++] = in[i];
    out[j] = 0;
}

static int window_dispatch(const void *impl, void *target, uint32_t opcode,
                           const struct wl_message *msg, union wl_argument *args)
{
    (void)impl; (void)opcode;
    struct wl_proxy *proxy = target;
    struct win *w = wl_proxy_get_user_data(proxy);
    if (strcmp(msg->name, "application_menu") == 0) {
        const char *service = args[0].s ? args[0].s : "";
        const char *path = args[1].s ? args[1].s : "";
        if (*service && *path)
            printf("menu %s %s %s\n", w->uuid, service, path);
        else
            printf("gone %s\n", w->uuid);
        fflush(stdout);
    } else if (strcmp(msg->name, "unmapped") == 0) {
        printf("gone %s\n", w->uuid);
        fflush(stdout);
        wl_proxy_destroy(proxy);
        free(w);
    }
    return 0;
}

static void watch_window(const char *uuid)
{
    struct win *w = calloc(1, sizeof *w);
    clean_uuid(uuid, w->uuid, sizeof w->uuid);
    struct org_kde_plasma_window *pw =
        org_kde_plasma_window_management_get_window_by_uuid(wm, uuid);
    wl_proxy_add_dispatcher((struct wl_proxy *)pw, window_dispatch, NULL, w);
}

static int wm_dispatch(const void *impl, void *target, uint32_t opcode,
                       const struct wl_message *msg, union wl_argument *args)
{
    (void)impl; (void)target; (void)opcode;
    /* window_with_uuid (v13+) trae el uuid; window_created (v17+) también. */
    if (strcmp(msg->name, "window_with_uuid") == 0)
        watch_window(args[1].s);
    else if (strcmp(msg->name, "window_created") == 0)
        watch_window(args[0].s);
    return 0;
}

static void global(void *data, struct wl_registry *reg, uint32_t name,
                   const char *iface, uint32_t version)
{
    (void)data;
    if (strcmp(iface, org_kde_plasma_window_management_interface.name) == 0) {
        uint32_t v = version;
        if (v > MAX_VERSION)
            v = MAX_VERSION;
        if (v > (uint32_t)org_kde_plasma_window_management_interface.version)
            v = org_kde_plasma_window_management_interface.version;
        wm = wl_registry_bind(reg, name, &org_kde_plasma_window_management_interface, v);
        wl_proxy_add_dispatcher((struct wl_proxy *)wm, wm_dispatch, NULL, NULL);
    }
}

static void global_remove(void *data, struct wl_registry *reg, uint32_t name)
{
    (void)data; (void)reg; (void)name;
}

static const struct wl_registry_listener registry_listener = { global, global_remove };

int main(void)
{
    /* Terminar junto con CataBar (si no, quedaría huérfano hasta el próximo evento). */
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (getppid() == 1)
        return 0;
    struct wl_display *display = wl_display_connect(NULL);
    if (!display) {
        fprintf(stderr, "catadesk-appmenu-watch: no hay display Wayland\n");
        return 1;
    }
    struct wl_registry *reg = wl_display_get_registry(display);
    wl_registry_add_listener(reg, &registry_listener, NULL);
    wl_display_roundtrip(display);
    if (!wm) {
        fprintf(stderr, "catadesk-appmenu-watch: el compositor no ofrece "
                        "org_kde_plasma_window_management\n");
        return 2;
    }
    printf("ready\n");
    fflush(stdout);
    while (wl_display_dispatch(display) != -1)
        ;
    return 0;
}
