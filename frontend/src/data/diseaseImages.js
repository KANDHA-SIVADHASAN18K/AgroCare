const commonsFile = (file, details = {}) => ({
  image: `https://commons.wikimedia.org/wiki/Special:FilePath/${encodeURIComponent(file)}?width=900`,
  credit: `https://commons.wikimedia.org/wiki/File:${encodeURIComponent(file.replace(/ /g, "_"))}`,
  ...details
});

export const diseaseImages = {
  "banana-panama-wilt": commonsFile("Panama disease Banana 2.jpg"),
  "banana-bunchy-top": commonsFile("Banana Bunch Top Virus.jpg"),
  "mango-anthracnose": commonsFile("Mango-anthracnose.jpg"),
  "mango-bacterial-canker": commonsFile("Bacterial black spot of mango (28687835021).jpg"),
  "brinjal-shoot-borer": commonsFile("Leucinodes orbonalis (Brinjal Fruit Borer).jpg"),
  "cabbage-diamondback-moth": commonsFile("Diamond-back moth (cabbage moth) (NH266) (14295694229).jpg"),
  "cabbage-black-rot": commonsFile("Cabbage (Brassica oleracea) Black rot (35710676671).jpg"),
  "soybean-frogeye-leafspot": commonsFile("Soja Mancha Ojo de Rana MOR.jpg"),
  "pepper-bacterial-leaf-spot": commonsFile("Bacterial leaf spot of pepper (14954536360).jpg"),
  "pepper-thrips": commonsFile("Scirtothrips dorsalis 341599216.jpg"),
  "onion-thrips": commonsFile("Thrips tabaci.jpg"),
  "onion-purple-blotch": commonsFile("Alternaria porri (396462144).jpg", {
    alt: "Alternaria porri, the fungus associated with onion purple blotch",
    caption: "Pathogen image"
  }),
  "cowpea-mosaic-virus": commonsFile("CowpeaMosaicVirus3D.png", {
    alt: "3D illustration of a cowpea mosaic virus particle",
    caption: "Virus illustration"
  }),
  "okra-yellow-vein-mosaic": commonsFile("Bhendi vein clearingPhoto-0028.jpg"),
  "wheat-rust": commonsFile("Wheat leaf rust on wheat.jpg"),
  "wheat-loose-smut": commonsFile("Ustilago tritici.jpg", {
    alt: "Ustilago tritici, the fungus that causes wheat loose smut",
    caption: "Pathogen image"
  }),
  "wheat-powdery-mildew": commonsFile("Erysiphe graminis.jpg"),
  "wheat-aphid": commonsFile("Schizaphis graminum usda.jpg")
};
