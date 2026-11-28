/**
 * Manejo seguro del flujo de autenticación en el cliente.
 * Se garantiza que ninguna credencial de conexión a base de datos sea expuesta
 * y que las contraseñas no se almacenen en almacenamiento persistente inseguro.
 */

function showAlert(type, message) {
    const container = document.getElementById('alert-container');
    const box = document.getElementById('alert-box');
    const msgEl = document.getElementById('alert-message');
    const iconEl = document.getElementById('alert-icon');

    if (!container || !box || !msgEl || !iconEl) return;

    container.classList.remove('hidden');

    if (type === 'error') {
        box.className = 'flex items-start gap-3 p-4 rounded-xl text-sm border bg-red-950/80 border-red-800 text-red-200';
        iconEl.innerHTML = '⚠️';
    } else if (type === 'success') {
        box.className = 'flex items-start gap-3 p-4 rounded-xl text-sm border bg-emerald-950/80 border-emerald-800 text-emerald-200';
        iconEl.innerHTML = '✓';
    } else {
        box.className = 'flex items-start gap-3 p-4 rounded-xl text-sm border bg-indigo-950/80 border-indigo-800 text-indigo-200';
        iconEl.innerHTML = 'ℹ️';
    }

    msgEl.textContent = message;
}

function hideAlert() {
    const container = document.getElementById('alert-container');
    if (container) {
        container.classList.add('hidden');
    }
}

async function handleLogin(event) {
    event.preventDefault();
    hideAlert();

    const usernameInput = document.getElementById('username_or_email');
    const passwordInput = document.getElementById('password');
    const submitBtn = document.getElementById('submit-btn');
    const spinner = document.getElementById('btn-spinner');
    const btnText = document.getElementById('btn-text');

    const username_or_email = usernameInput.value.trim();
    const password = passwordInput.value;

    if (!username_or_email || !password) {
        showAlert('error', 'Por favor complete todos los campos.');
        return;
    }

    // Activar estado de carga
    submitBtn.disabled = true;
    spinner.classList.remove('hidden');
    btnText.textContent = 'Verificando credenciales...';

    try {
        const response = await fetch('/api/auth/login', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'application/json',
            },
            body: JSON.stringify({
                username_or_email: username_or_email,
                password: password,
            }),
        });

        const data = await response.json();

        if (response.ok) {
            showAlert('success', 'Credenciales válidas. Redirigiendo al dashboard...');
            btnText.textContent = 'Acceso concedido ✓';
            
            // Opcional: almacenar token temporalmente en sessionStorage para clientes API
            if (data.access_token) {
                sessionStorage.setItem('api_token', data.access_token);
            }

            // Redirigir al dashboard protegido
            setTimeout(() => {
                window.location.href = '/dashboard';
            }, 600);
        } else {
            const errorMsg = data.detail || 'Error al iniciar sesión. Intente nuevamente.';
            showAlert('error', errorMsg);
            submitBtn.disabled = false;
            spinner.classList.add('hidden');
            btnText.textContent = 'Ingresar al Dashboard';
        }
    } catch (err) {
        console.error('Error de red en inicio de sesión:', err);
        showAlert('error', 'Error de conexión con el servidor. Verifique su red.');
        submitBtn.disabled = false;
        spinner.classList.add('hidden');
        btnText.textContent = 'Ingresar al Dashboard';
    }
}
