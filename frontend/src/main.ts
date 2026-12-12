import { createApp } from "vue";
import { createPinia } from "pinia";
import "./index.css";
import App from "./App.vue";
import { i18n } from "./i18n";
import { router } from "./router";
import "./pwa";

const app = createApp(App);
app.use(createPinia()).use(i18n).use(router).mount("#app");
