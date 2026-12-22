// Duas interfaces na mesma app: a nova e a clássica. A escolha fica guardada neste aparelho.
export type Ui = "nova" | "classica";
export const currentUi = (): Ui => (localStorage.getItem("ui") === "classica" ? "classica" : "nova");
export function switchUi(to: Ui) { localStorage.setItem("ui", to); location.reload(); }
