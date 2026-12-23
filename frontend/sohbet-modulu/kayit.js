/**
 * Panelin modülü yüklediği giriş dosyası.
 *
 * Panel bu dosyayı bir <script type="module"> etiketiyle yükler. Dosya modülü
 * `window.CronbiSohbet` adına yazar. Böylece panelin paketleyicisi bu dosyalara dokunmaz.
 */
import { sohbetModulunuBagla } from './sohbet-modulu.js';

window.CronbiSohbet = { sohbetModulunuBagla };
