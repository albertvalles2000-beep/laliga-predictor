# Banderas

SVG en formato 4x3 del paquete npm `flag-icons@7.2.3` (https://github.com/lipis/flag-icons, licencia MIT, (c) Panayiotis Lipiridis).
Solo están los países que salen en nuestros datos de jugadores y entrenadores. Los usa `futbol/banderas.py`, que las mete
dentro de cada panel como data URI (el panel no puede cargar imágenes externas).

Once banderas pesaban entre 15 y 180 KB por llevar el escudo dibujado (España, Serbia, Bolivia, México, Montenegro,
República Dominicana, Croacia, Andorra, Ecuador, Paraguay, San Marino): en esas se ha dejado solo el campo de colores,
dibujado a mano con los mismos colores, para que el panel no engorde. A 16 px no se nota.
