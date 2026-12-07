# uni-app wgt and APK shell layout

## APK shell

- Business logic: `assets/apps/__UNI__<id>/www/app-service.js` — plaintext even when the dex is packed.
- Companions: `app-view.js`, `app-config.js`, `app-config-service.js`, `manifest.json`.
- Grep endpoints: `grep -oE '"/api/[A-Za-z0-9_/.-]+"' app-service.js | sort -u`.

## wgt bundle

A wgt is a zip whose root holds:

- `manifest.json` — `{"id":"__UNI__...","name":"...","version":{"name":"1.0.6","code":106}}`; the version code tells you whether it is newer than the installed APK.
- `app-service.js` — the compiled business logic.
- `app-config-service.js`, `static/`, `__uniapp*.js`.

Extraction:

```sh
curl -sk <url> -o app.wgt
unzip -o app.wgt -d wgt
grep -aoE 'API_BASE_URL[^,}]{0,120}' wgt/app-service.js
```

The API base appears as a JS constant, for example `API_BASE_URL:"http://203.0.113.10:31221"`, and elsewhere as `getApp().globalData.baseUrl + "/api/..."`.

## Server-side pointers to other bundles

The settings endpoint (`/api/index/get_setting` or equivalent) commonly returns:

- `android_url` — APK on an object store.
- `hot_file` — the current hot-update bundle on a CDN.
- `app_hot_update`, `app_hot_update_lx` — admin-supplied update URLs.
- `line_list[].url` — alternate API lines.
- `service_url`, `notify_domain`, `zhibo_url` — kefu, payment notify, livestream hosts.

Each is a candidate for another bundle or a new origin. Pull every one before concluding the client holds no new infrastructure.

## Diffing builds

```sh
grep -oE '"/api/[A-Za-z0-9_/.-]+"' apk_app-service.js | sort -u > old.txt
grep -oE '"/api/[A-Za-z0-9_/.-]+"' wgt/app-service.js | sort -u > new.txt
comm -23 new.txt old.txt   # endpoints only in the bundle
```

No diff means the bundle is the same build; stop that branch and pivot to the infrastructure ends you already have.
