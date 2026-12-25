const categories = {
  montant_standardise: "Montant",
  heure: "Heure",
  entertainment: "Loisirs",
  food_dining: "Restauration",
  gas_transport: "Carburant et transport",
  grocery_net: "Courses en ligne",
  grocery_pos: "Courses en magasin",
  health_fitness: "Santé et sport",
  home: "Maison",
  kids_pets: "Enfants et animaux",
  misc_net: "Divers en ligne",
  misc_pos: "Divers en magasin",
  personal_care: "Soins personnels",
  shopping_net: "Shopping en ligne",
  shopping_pos: "Shopping en magasin",
  travel: "Voyages",
};
export const label = (key) => categories[key.replace(/^cat_/, "")] || key;
export const money = (x) =>
  x.toLocaleString("fr-FR", { style: "currency", currency: "USD" });
export const date = (x) => new Date(x).toLocaleString("fr-FR");
export const model = (m) => (m === "Duo" ? "AE + LSTM" : m);
