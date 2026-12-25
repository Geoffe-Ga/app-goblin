const button = document.querySelector<HTMLButtonElement>("#ask")!;
const answer = document.querySelector<HTMLParagraphElement>("#answer")!;

button.addEventListener("click", async () => {
  const reply = await fetch("/openings");
  const { openings } = (await reply.json()) as { openings: string[] };
  answer.textContent = openings.join(", ");
});
