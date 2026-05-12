(() => {
  const canvas = document.createElement("canvas");
  canvas.className = "cursor-field";
  canvas.setAttribute("aria-hidden", "true");
  document.body.prepend(canvas);

  const ctx = canvas.getContext("2d");
  const pointer = {
    x: window.innerWidth * 0.62,
    y: window.innerHeight * 0.42,
    px: window.innerWidth * 0.62,
    py: window.innerHeight * 0.42,
    moving: false,
    lastMove: performance.now(),
  };
  let width = 0;
  let height = 0;
  let dpr = 1;
  let particles = [];

  const palette = [
    [34, 211, 238],
    [56, 217, 158],
    [139, 92, 246],
    [248, 196, 74],
  ];

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth;
    height = window.innerHeight;
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const count = width < 760 ? 58 : 96;
    particles = Array.from({ length: count }, (_, index) => {
      const color = palette[index % palette.length];
      return {
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.6,
        vy: (Math.random() - 0.5) * 0.6,
        size: 1.2 + Math.random() * 2.2,
        phase: Math.random() * Math.PI * 2,
        color,
      };
    });
  }

  function moveTo(event) {
    pointer.px = pointer.x;
    pointer.py = pointer.y;
    pointer.x = event.clientX;
    pointer.y = event.clientY;
    pointer.moving = true;
    pointer.lastMove = performance.now();
  }

  function updateParticle(particle, index, now, idle) {
    const age = now * 0.001 + particle.phase;
    const ring = 34 + (index % 8) * 7 + Math.sin(age * 1.8) * 8;
    const angle = (index / particles.length) * Math.PI * 2 + age * 0.55;
    const idleX = pointer.x + Math.cos(angle) * ring;
    const idleY = pointer.y + Math.sin(angle) * ring;
    const spreadX = pointer.x - (pointer.x - pointer.px) * 5 + Math.sin(age + index) * 70;
    const spreadY = pointer.y - (pointer.y - pointer.py) * 5 + Math.cos(age * 1.2 + index) * 48;
    const targetX = idle ? idleX : spreadX;
    const targetY = idle ? idleY : spreadY;
    const force = idle ? 0.022 : 0.012;
    particle.vx += (targetX - particle.x) * force;
    particle.vy += (targetY - particle.y) * force;
    particle.vx *= idle ? 0.86 : 0.9;
    particle.vy *= idle ? 0.86 : 0.9;
    particle.x += particle.vx;
    particle.y += particle.vy;

    if (particle.x < -80 || particle.x > width + 80 || particle.y < -80 || particle.y > height + 80) {
      particle.x = Math.random() * width;
      particle.y = Math.random() * height;
      particle.vx = 0;
      particle.vy = 0;
    }
  }

  function drawParticle(particle, idle) {
    const [r, g, b] = particle.color;
    const glow = ctx.createRadialGradient(particle.x, particle.y, 0, particle.x, particle.y, particle.size * 9);
    glow.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${idle ? 0.42 : 0.36})`);
    glow.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0)`);
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(particle.x, particle.y, particle.size * 9, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = `rgba(235, 255, 255, ${idle ? 0.82 : 0.68})`;
    ctx.beginPath();
    ctx.arc(particle.x, particle.y, particle.size, 0, Math.PI * 2);
    ctx.fill();
  }

  function drawConnections(idle) {
    const maxDistance = idle ? 86 : 58;
    for (let i = 0; i < particles.length; i += 1) {
      for (let j = i + 1; j < particles.length; j += 1) {
        const a = particles[i];
        const b = particles[j];
        const distance = Math.hypot(a.x - b.x, a.y - b.y);
        if (distance > maxDistance) continue;
        const alpha = (1 - distance / maxDistance) * (idle ? 0.18 : 0.1);
        ctx.strokeStyle = `rgba(94, 234, 212, ${alpha})`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }
    }
  }

  function frame(now) {
    const idle = now - pointer.lastMove > 380;
    pointer.moving = !idle;
    ctx.clearRect(0, 0, width, height);
    ctx.globalCompositeOperation = "lighter";
    for (let i = 0; i < particles.length; i += 1) {
      updateParticle(particles[i], i, now, idle);
      drawParticle(particles[i], idle);
    }
    drawConnections(idle);
    ctx.globalCompositeOperation = "source-over";
    requestAnimationFrame(frame);
  }

  window.addEventListener("resize", resize);
  window.addEventListener("pointermove", moveTo, { passive: true });
  window.addEventListener("pointerdown", (event) => {
    moveTo(event);
    for (const particle of particles) {
      particle.vx += (Math.random() - 0.5) * 9;
      particle.vy += (Math.random() - 0.5) * 9;
    }
  });

  resize();
  requestAnimationFrame(frame);
})();
