
function ejecutarBackup(dbName) {
    mostrarAlerta(`Generando respaldo de '${dbName}'... Por favor espera.`, 'info');

  
    window.location.href = `/api/backup/${dbName}`;
}


function ejecutarRestore(dbName) {
    const fileInput = document.getElementById(`file-${dbName}`);
    const file = fileInput.files[0];

    if (!file) {
        mostrarAlerta(`Por favor, selecciona primero un archivo .sql para la base de datos ${dbName}.`, 'warning');
        return;
    }

    if (!file.name.toLowerCase().endsWith('.sql')) {
        mostrarAlerta('Formato inválido: el archivo de respaldo debe tener extensión .sql.', 'warning');
        return;
    }

    if (file.size === 0) {
        mostrarAlerta('El archivo .sql seleccionado está vacío (0 bytes).', 'warning');
        return;
    }

    
    if (!confirm(`¿Estás seguro de que deseas restaurar la base de datos '${dbName}'? Esto sobrescribirá todos los datos actuales.`)) {
        return;
    }

    mostrarAlerta('Restaurando base de datos... No cierres esta ventana.', 'info');

    
    const formData = new FormData();
    formData.append('backup_file', file);

    fetch(`/api/restore/${dbName}`, {
        method: 'POST',
        body: formData
    })
    .then(response => response.json())
    .then(data => {
        if (data.status === 'success') {
            mostrarAlerta(data.message, 'success');
            fileInput.value = ''; 
        } else {
            mostrarAlerta(`Error: ${data.message}`, 'danger');
        }
    })
    .catch(error => {
        console.error('Error:', error);
        mostrarAlerta('Ocurrió un error de red al intentar restaurar la base de datos.', 'danger');
    });
}


function mostrarAlerta(mensaje, tipo) {
    const container = document.getElementById('alert-container');
    container.innerHTML = `
        <div class="alert alert-${tipo} alert-dismissible fade show shadow-sm d-flex align-items-center" role="alert">
            <i class="bi ${tipo === 'success' ? 'bi-check-circle-fill' : tipo === 'danger' ? 'bi-dash-circle-fill' : 'bi-info-circle-fill'} me-2"></i>
            <div>${mensaje}</div>
            <button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>
        </div>
    `;
}