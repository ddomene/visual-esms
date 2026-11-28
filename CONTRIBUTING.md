# Contribuir a Visual ESMS

¡Gracias por tu interés en mejorar **Visual ESMS**!

## Flujo recomendado

1. Haz un *fork* del repositorio y crea una rama descriptiva (`git checkout -b feat/mi-mejora`).
2. Instala las dependencias de desarrollo:
   ```bash
   python -m venv .venv
   pip install -r requirements-dev.txt
   ```
3. Realiza tus cambios manteniendo el repositorio limpio de datos reales de ligas privadas e imágenes con copyright.
4. Ejecuta las pruebas y el linter antes de abrir tu Pull Request:
   ```bash
   ruff check .
   pytest -v
   ```
5. Asegúrate de devolver el espacio de trabajo al estado en blanco si probaste el modo demo (`python scripts/demo_manager.py --reset`).

## Convenciones

- Python **3.10+** con finales de línea `LF`.
- No hardcodear credenciales, nombres de ligas concretas ni URLs privadas: usa variables de entorno o los paneles de configuración de `/admin`.
- Toda ruta de escritura administrativa debe llevar `@admin_required`.
