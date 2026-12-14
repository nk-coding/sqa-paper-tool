/**
 * draw.io as the SQA Paper Tool embeds it (docs/develop/drawio.md): replaces the release's
 * js/PreConfig.js (infra/drawio/fetch.sh). Runs before draw.io starts, so the settings hold
 * whatever URL the page is opened with: nothing but this origin is ever contacted.
 */
window.DRAWIO_PUBLIC_BUILD = true;
// No export server: PDF and PNG are made in the browser, never by convert.diagrams.net.
window.EXPORT_URL = null;
window.PLANT_URL = null;
window.DRAWIO_BASE_URL = null;
window.DRAWIO_VIEWER_URL = null;
window.DRAWIO_LIGHTBOX_URL = null;
window.DRAWIO_LOG_URL = null;
window.DRAW_MATH_URL = 'math4/es5';
window.DRAWIO_CONFIG = null;
// lockdown/stealth/offline: no cloud storage, logging, icon search, real-time cache, AI or
// remote export; pwa=0: no service worker of draw.io's own; plugins=0: no code from elsewhere.
urlParams['sync'] = 'manual';
urlParams['lockdown'] = '1';
urlParams['stealth'] = '1';
urlParams['offline'] = '1';
urlParams['pwa'] = '0';
urlParams['plugins'] = '0';
urlParams['gapi'] = '0';
urlParams['db'] = '0';
urlParams['od'] = '0';
urlParams['gh'] = '0';
urlParams['gl'] = '0';
urlParams['tr'] = '0';
urlParams['ms365'] = '0';
urlParams['picker'] = '0';
urlParams['splash'] = '0';
