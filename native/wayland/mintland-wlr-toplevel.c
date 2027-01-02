/*
 * mintland-wlr-toplevel.c — список окон через zwlr_foreign_toplevel_management_v1.
 *
 * Используется Wayland-адаптером Mintland как универсальный источник
 * состояния окон на wlroots-композиторах (labwc, river, wayfire, sway и
 * т. п.), когда нет композитор-специфичного CLI. Протокол не отдаёт
 * геометрию окна, но сообщает состояние activated/maximized/fullscreen/
 * minimized и выходы (outputs), чего достаточно для авто-паузы.
 *
 * Вывод: одна JSON-строка — массив объектов
 *   {"app_id":..., "title":..., "states":[...], "outputs":[...]}
 * Код возврата 0 — успех, 3 — композитор не поддерживает протокол.
 */

#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <wayland-client.h>
#include "wlr-foreign-toplevel-client-protocol.h"

struct output_info {
    struct wl_list link;
    struct wl_output *wl;
    char *name;
};

struct toplevel_info {
    struct wl_list link;
    struct zwlr_foreign_toplevel_handle_v1 *handle;
    char *title;
    char *app_id;
    uint32_t state_mask;
    struct wl_output *outputs[8];
    int n_outputs;
    int closed;
};

static struct wl_list outputs;
static struct wl_list toplevels;
static struct zwlr_foreign_toplevel_manager_v1 *manager;
static int protocol_supported;

static void output_name(void *data, struct wl_output *wl, const char *name)
{
    struct output_info *o = data;
    (void)wl;
    free(o->name);
    o->name = name ? strdup(name) : NULL;
}

static void output_geometry(void *data, struct wl_output *wl, int32_t x,
                            int32_t y, int32_t pw, int32_t ph, int32_t subpixel,
                            const char *make, const char *model, int32_t transform)
{
    (void)data; (void)wl; (void)x; (void)y; (void)pw; (void)ph;
    (void)subpixel; (void)make; (void)model; (void)transform;
}
static void output_mode(void *data, struct wl_output *wl, uint32_t flags,
                        int32_t w, int32_t h, int32_t refresh)
{
    (void)data; (void)wl; (void)flags; (void)w; (void)h; (void)refresh;
}
static void output_done(void *data, struct wl_output *wl)
{
    (void)data; (void)wl;
}
static void output_scale(void *data, struct wl_output *wl, int32_t factor)
{
    (void)data; (void)wl; (void)factor;
}
static void output_description(void *data, struct wl_output *wl,
                               const char *description)
{
    (void)data; (void)wl; (void)description;
}

static const struct wl_output_listener output_listener = {
    .geometry = output_geometry,
    .mode = output_mode,
    .done = output_done,
    .scale = output_scale,
    .name = output_name,
    .description = output_description,
};

static void tl_title(void *data, struct zwlr_foreign_toplevel_handle_v1 *h,
                     const char *title)
{
    struct toplevel_info *t = data;
    (void)h;
    free(t->title);
    t->title = title ? strdup(title) : NULL;
}

static void tl_app_id(void *data, struct zwlr_foreign_toplevel_handle_v1 *h,
                      const char *app_id)
{
    struct toplevel_info *t = data;
    (void)h;
    free(t->app_id);
    t->app_id = app_id ? strdup(app_id) : NULL;
}

static void tl_output_enter(void *data, struct zwlr_foreign_toplevel_handle_v1 *h,
                            struct wl_output *output)
{
    struct toplevel_info *t = data;
    (void)h;
    for (int i = 0; i < t->n_outputs; i++) {
        if (t->outputs[i] == output)
            return;
    }
    if (t->n_outputs < 8)
        t->outputs[t->n_outputs++] = output;
}

static void tl_output_leave(void *data, struct zwlr_foreign_toplevel_handle_v1 *h,
                            struct wl_output *output)
{
    struct toplevel_info *t = data;
    (void)h;
    for (int i = 0; i < t->n_outputs; i++) {
        if (t->outputs[i] == output) {
            t->outputs[i] = t->outputs[--t->n_outputs];
            return;
        }
    }
}

static void tl_state(void *data, struct zwlr_foreign_toplevel_handle_v1 *h,
                     struct wl_array *state)
{
    struct toplevel_info *t = data;
    (void)h;
    uint32_t mask = 0;
    uint32_t *values = state->data;
    size_t count = state->size / sizeof(uint32_t);
    for (size_t i = 0; i < count; i++) {
        if (values[i] < 32)
            mask |= (1u << values[i]);
    }
    t->state_mask = mask;
}

static void tl_done(void *data, struct zwlr_foreign_toplevel_handle_v1 *h)
{
    (void)data; (void)h;
}

static void tl_closed(void *data, struct zwlr_foreign_toplevel_handle_v1 *h)
{
    struct toplevel_info *t = data;
    (void)h;
    t->closed = 1;
}

static void tl_parent(void *data, struct zwlr_foreign_toplevel_handle_v1 *h,
                      struct zwlr_foreign_toplevel_handle_v1 *parent)
{
    (void)data; (void)h; (void)parent;
}

static const struct zwlr_foreign_toplevel_handle_v1_listener tl_listener = {
    .title = tl_title,
    .app_id = tl_app_id,
    .output_enter = tl_output_enter,
    .output_leave = tl_output_leave,
    .state = tl_state,
    .done = tl_done,
    .closed = tl_closed,
    .parent = tl_parent,
};

static void mgr_toplevel(void *data,
                         struct zwlr_foreign_toplevel_manager_v1 *mgr,
                         struct zwlr_foreign_toplevel_handle_v1 *handle)
{
    (void)data; (void)mgr;
    struct toplevel_info *t = calloc(1, sizeof(*t));
    if (!t)
        return;
    t->handle = handle;
    wl_list_insert(&toplevels, &t->link);
    zwlr_foreign_toplevel_handle_v1_add_listener(handle, &tl_listener, t);
}

static void mgr_finished(void *data, struct zwlr_foreign_toplevel_manager_v1 *mgr)
{
    (void)data; (void)mgr;
    protocol_supported = 0;
}

static const struct zwlr_foreign_toplevel_manager_v1_listener mgr_listener = {
    .toplevel = mgr_toplevel,
    .finished = mgr_finished,
};

static void registry_global(void *data, struct wl_registry *registry,
                            uint32_t name, const char *interface,
                            uint32_t version)
{
    (void)data;
    if (strcmp(interface, zwlr_foreign_toplevel_manager_v1_interface.name) == 0) {
        uint32_t v = version < 3 ? version : 3;
        manager = wl_registry_bind(registry, name,
                                   &zwlr_foreign_toplevel_manager_v1_interface, v);
        zwlr_foreign_toplevel_manager_v1_add_listener(manager, &mgr_listener, NULL);
        protocol_supported = 1;
    } else if (strcmp(interface, wl_output_interface.name) == 0) {
        uint32_t v = version < 4 ? version : 4;
        struct output_info *o = calloc(1, sizeof(*o));
        if (!o)
            return;
        o->wl = wl_registry_bind(registry, name, &wl_output_interface, v);
        wl_list_insert(&outputs, &o->link);
        if (v >= 4)
            wl_output_add_listener(o->wl, &output_listener, o);
    }
}

static void registry_global_remove(void *data, struct wl_registry *registry,
                                   uint32_t name)
{
    (void)data; (void)registry; (void)name;
}

static const struct wl_registry_listener registry_listener = {
    .global = registry_global,
    .global_remove = registry_global_remove,
};

static void print_json_string(const char *s)
{
    putchar('"');
    if (s) {
        for (const unsigned char *p = (const unsigned char *)s; *p; p++) {
            switch (*p) {
            case '"': fputs("\\\"", stdout); break;
            case '\\': fputs("\\\\", stdout); break;
            case '\n': fputs("\\n", stdout); break;
            case '\r': fputs("\\r", stdout); break;
            case '\t': fputs("\\t", stdout); break;
            default:
                if (*p < 0x20)
                    printf("\\u%04x", *p);
                else
                    putchar(*p);
            }
        }
    }
    putchar('"');
}

static const char *output_name_for(struct wl_output *wl)
{
    struct output_info *o;
    wl_list_for_each(o, &outputs, link) {
        if (o->wl == wl)
            return o->name;
    }
    return NULL;
}

int main(void)
{
    wl_list_init(&outputs);
    wl_list_init(&toplevels);

    struct wl_display *display = wl_display_connect(NULL);
    if (!display) {
        fprintf(stderr, "mintland-wlr-toplevel: cannot connect to Wayland display\n");
        return 1;
    }
    struct wl_registry *registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &registry_listener, NULL);
    wl_display_roundtrip(display);
    if (!manager) {
        wl_display_disconnect(display);
        return 3;
    }
    /* Первый roundtrip — первичные события toplevel/handle и имена выходов. */
    wl_display_roundtrip(display);
    wl_display_roundtrip(display);

    putchar('[');
    int first = 1;
    struct toplevel_info *t;
    wl_list_for_each(t, &toplevels, link) {
        if (t->closed)
            continue;
        if (!first)
            putchar(',');
        first = 0;
        fputs("{\"app_id\":", stdout);
        print_json_string(t->app_id);
        fputs(",\"title\":", stdout);
        print_json_string(t->title);
        fputs(",\"states\":[", stdout);
        int first_state = 1;
        static const char *names[] = {
            "maximized", "minimized", "activated", "fullscreen"
        };
        for (int i = 0; i < 4; i++) {
            if (t->state_mask & (1u << i)) {
                if (!first_state)
                    putchar(',');
                first_state = 0;
                printf("\"%s\"", names[i]);
            }
        }
        fputs("],\"outputs\":[", stdout);
        int first_out = 1;
        for (int i = 0; i < t->n_outputs; i++) {
            const char *name = output_name_for(t->outputs[i]);
            if (!name)
                continue;
            if (!first_out)
                putchar(',');
            first_out = 0;
            print_json_string(name);
        }
        fputs("]}", stdout);
    }
    puts("]");
    fflush(stdout);
    wl_display_disconnect(display);
    return 0;
}
