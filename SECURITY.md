# Política de Seguridad

## Reportar una vulnerabilidad

Si detectas una vulnerabilidad de seguridad en **Visual ESMS**, por favor **no abras un issue público** con detalles explotables.

En su lugar:
1. Utiliza la pestaña **Security → Report a vulnerability** del repositorio en GitHub (Private Vulnerability Reporting), o contacta directamente con el mantenedor (`@ddomene`).
2. Incluye pasos reproducibles, versión de Python y el impacto estimado.

## Buenas prácticas al desplegar

- Copia `.env.example` a `.env` y nunca subas `.env`, `data/analytics.db` ni `data/forum_sources.json` a un repositorio público.
- Configura siempre `SECRET_KEY`, `ADMIN_PASSWORD_HASH` y `ANALYTICS_SALT` con valores aleatorios únicos.
- Mantén `ESMS_DEV_MODE=0` y `SESSION_COOKIE_SECURE=1` cuando sirvas la aplicación detrás de HTTPS en producción.
