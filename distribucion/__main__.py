import sys

from .terminal import main

# Con el método spawn, cada trabajador importa de nuevo el módulo principal;
# la protección evita que vuelva a ejecutar la aplicación.
if __name__ == "__main__":
    sys.exit(main())
