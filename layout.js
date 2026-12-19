() => {
  // Runs in the browser: drag handles to resize the side columns, and buttons to fold them.

  function addDragHandle(layout, column, side) {
    const handle = document.createElement("div");
    handle.className = `drag-handle ${side}`;
    column.appendChild(handle);
    handle.addEventListener("mousedown", (start) => {
      start.preventDefault();
      const startX = start.clientX;
      const startWidth = column.getBoundingClientRect().width;
      const move = (event) => {
        const moved = side === "left" ? event.clientX - startX : startX - event.clientX;
        const width = Math.min(Math.max(startWidth + moved, 180), 760);
        layout.style.setProperty(`--${side}-width`, `${width}px`);
      };
      const stop = () => {
        document.body.classList.remove("dragging");
        document.removeEventListener("mousemove", move);
        document.removeEventListener("mouseup", stop);
      };
      document.body.classList.add("dragging");
      document.addEventListener("mousemove", move);
      document.addEventListener("mouseup", stop);
    });
  }

  function addFoldButton(layout, center, side, name) {
    const button = document.createElement("button");
    button.className = `panel-toggle ${side}`;
    const update = () => {
      const closed = layout.classList.contains(`${side}-closed`);
      button.textContent = side === "left" ? (closed ? `› ${name}` : `‹ ${name}`) : (closed ? `${name} ‹` : `${name} ›`);
    };
    button.addEventListener("click", () => {
      layout.classList.toggle(`${side}-closed`);
      update();
    });
    update();
    center.appendChild(button);
  }

  function setUp() {
    const layout = document.querySelector("#layout");
    const center = document.querySelector("#center-column");
    if (!layout || !center) {  // Gradio has not drawn the page yet: try again shortly
      setTimeout(setUp, 100);
      return;
    }
    addDragHandle(layout, document.querySelector("#left-column"), "left");
    addDragHandle(layout, document.querySelector("#right-column"), "right");
    addFoldButton(layout, center, "left", "Researches");
    addFoldButton(layout, center, "right", "Roadmap");
  }

  setUp();
}
