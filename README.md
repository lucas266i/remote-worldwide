# Remote Worldwide

Portal estático en español para descubrir empleo remoto. Incluye 1.086 referencias de empresas y plataformas y 99 referencias iniciales de anuncios de Remote OK, Workana y DameTrabajo.

## Probar
Abre index.html en un navegador. No necesitas instalar nada.

## GitHub Pages
1. Crea un repositorio público nuevo llamado remote-worldwide.
2. Sube el contenido de esta carpeta, incluidos los archivos ocultos .github/workflows, a la rama main.
3. En Settings > Pages, selecciona GitHub Actions como fuente.
4. En Actions ejecuta "Publicar directorio en GitHub Pages", y después "Actualizar ofertas remotas". La actualización diaria está configurada a las 12:15 UTC (07:15 Colombia).
5. El sitio se mostrará en Settings > Pages cuando el despliegue termine.

El workflow de actualización necesita permiso contents: write para guardar jobs.js. El workflow de Pages se dispara tras una actualización exitosa y también al enviar cambios a main. Los workflows no están todavía ejecutados.

## Datos
El catálogo es una selección editorial de bolsas de empleo (algunas generalistas, donde se debe buscar remoto) y datos de Remote In Tech: https://remoteintech.company/companies/ — https://github.com/remoteintech/remote-jobs (ISC). No confundir referencias comunitarias con confirmación de contratación actual en cada país. La lengua del catálogo editorial indica la lengua predominante de búsqueda, no un requisito de contratación.

La actualización en Node.js consulta Remote OK y Jobicy, conserva publicaciones de hasta 30 días, deduplica y atribuye cada fuente con enlace directo a su anuncio. Puede haber ofertas expiradas y categorías con pocos anuncios. No se copian logos ni descripciones. API docs: https://remoteok.com/api y https://jobicy.com/jobs-rss-feed. No se requiere una clave para la consulta pública configurada.

## Monetización (fase 2)
No se ha activado publicidad. GitHub sirve para versionar y publicar una demo no comercial. Para un negocio con anuncios pagados, usa un hosting compatible con fines comerciales y dominio propio, por ejemplo Cloudflare Pages u otro equivalente previa revisión de términos. Prepara páginas originales, contenido útil, contacto, privacidad, consentimiento adecuado, ads.txt (cuando tengas ID de editor), anuncios patrocinados identificados y un backend para cobros. No recolectes tarjetas directamente. No hay garantía de aprobación de AdSense ni ingresos. Revisa términos de cada fuente antes de monetizar.

## Seguridad
No se solicitan datos personales ni contraseñas. Los favoritos y tareas son locales. Los enlaces de terceros se abren en una pestaña nueva, y los datos se escapan antes de renderizar.


## Buscador avanzado y ampliación
Filtros de habilidades, idiomas mencionados, experiencia explícita, formación, región, contrato y salario informado. Rankings semanales/mensuales hasta 50 por área y exportación CSV. El catálogo se amplía hasta 8.000 organizaciones distintas con evidencias de empleo remoto cuando hay datos disponibles, sin rellenar con duplicados. Los registros históricos no implican vacantes actuales. Fuentes: [Lynceus](https://huggingface.co/datasets/Lynceus/jobs) y [CloudJobs](https://cloudjobs.io/datasets/companies) (CC BY 4.0); [RocketList](https://rocketlist.ai), [repositorio](https://github.com/rocketlist-ai/startup-jobs) (ODC-By 1.0). Adaptación de nombres, localizaciones y metadatos de descubrimiento; conservar atribución. Jobicy se consulta con su API pública paginada y se enlaza a la fuente.
