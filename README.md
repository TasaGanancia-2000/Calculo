# La rentabilidad del capital en seis grandes economías

Sitio estático con series de la tasa de ganancia de EE.UU., Alemania, Japón, Reino Unido, Francia y China (PWT 11.0, EU KLEMS & INTANProd 2025, WIOD 2016).

- `index.html`: la página (sin dependencias externas).
- `datos/`: series en CSV y Excel generadas por el pipeline.
- `codigo/pipeline_tasa_ganancia.py`: reconstrucción del cálculo. Reproduce casi todas las cifras del informe; el sector productivo de Japón difiere un poco.

## Publicar en GitHub Pages
1. Crear un repositorio nuevo en GitHub y subir el contenido de esta carpeta.
2. Settings → Pages → Source: *Deploy from a branch* → rama `main`, carpeta `/ (root)`.
3. La página queda en `https://TU-USUARIO.github.io/NOMBRE-DEL-REPO/`.

## Repetir el cálculo
Descargar pwt110.xlsx (GGDC), national_accounts.csv y capital_accounts.csv (EU KLEMS & INTANProd 2025) y Socio_Economic_Accounts.xlsx (WIOD 2016) en una carpeta y correr:
`python codigo/pipeline_tasa_ganancia.py --entrada CARPETA --salida datos`
Requiere pandas, numpy y openpyxl. Luego hay que actualizar a mano los datos embebidos en `index.html`.

## Fuentes
Penn World Table 11.0 (Groningen Growth and Development Centre); EU KLEMS & INTANProd 2025; WIOD Socio-Economic Accounts, release 2016 (Timmer et al.).
