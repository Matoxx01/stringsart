// Animación avanzada del string art
function createAdvancedStringArt() {
    const container = document.getElementById('stringAnimation');
    const radius = 130;
    const centerX = 150;
    const centerY = 150;
    const pinCount = 16;
    
    // Limpiar contenido previo
    container.innerHTML = '';
    
    // Crear pines con diferentes tamaños
    const pins = [];
    for (let i = 0; i < pinCount; i++) {
        const angle = (i / pinCount) * 2 * Math.PI;
        const x = centerX + Math.cos(angle) * radius - 6;
        const y = centerY + Math.sin(angle) * radius - 6;
        
        const pin = document.createElement('div');
        pin.className = 'pin';
        pin.style.left = x + 'px';
        pin.style.top = y + 'px';
        pin.style.animationDelay = (i * 0.15) + 's';
        pin.style.width = (8 + Math.random() * 8) + 'px';
        pin.style.height = pin.style.width;
        
        container.appendChild(pin);
        pins.push({ x: x + 6, y: y + 6 });
    }
    
    // Crear múltiples capas de líneas
    const lineConfigs = [
        { step: 5, delay: 0, opacity: 0.8 },
        { step: 7, delay: 1, opacity: 0.6 },
        { step: 3, delay: 2, opacity: 0.4 }
    ];
    
    lineConfigs.forEach(config => {
        for (let i = 0; i < pinCount; i++) {
            const startPin = pins[i];
            const endPin = pins[(i + config.step) % pinCount];
            
            const dx = endPin.x - startPin.x;
            const dy = endPin.y - startPin.y;
            const length = Math.sqrt(dx * dx + dy * dy);
            const angle = Math.atan2(dy, dx) * 180 / Math.PI;
            
            const line = document.createElement('div');
            line.className = 'string-line';
            line.style.left = startPin.x + 'px';
            line.style.top = startPin.y + 'px';
            line.style.width = length + 'px';
            line.style.transform = `rotate(${angle}deg)`;
            line.style.animationDelay = (i * 0.2 + config.delay) + 's';
            line.style.opacity = config.opacity;
            
            container.appendChild(line);
        }
    });
}

// Inicialización cuando se carga la página
document.addEventListener('DOMContentLoaded', function() {
    // Inicializar la animación del string art
    createAdvancedStringArt();
    
    // Regenerar string art cada 12 segundos
    setInterval(createAdvancedStringArt, 12000);
});

// Efecto de paralaje en scroll
let ticking = false;
function updateParallax() {
    const scrolled = window.pageYOffset;
    const stringArt = document.querySelector('.string-art-animation');
    
    if (stringArt) {
        stringArt.style.transform = `translateY(${scrolled * 0.1}px) rotate(${scrolled * 0.02}deg)`;
    }
    
    ticking = false;
}

window.addEventListener('scroll', function() {
    if (!ticking) {
        requestAnimationFrame(updateParallax);
        ticking = true;
    }
});