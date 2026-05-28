// Shared dialog behavior for confirmation prompts and modal form actions.
(function () {
  function closeDialog(dialog) {
    if (dialog) dialog.hidden = true;
  }

  function openDialog(id) {
    var dialog = document.getElementById(id);
    if (!dialog) return;
    dialog.hidden = false;
    var firstInput = dialog.querySelector('input, button, select, textarea, a[href]');
    if (firstInput) firstInput.focus();
  }

  document.addEventListener('click', function (event) {
    var opener = event.target.closest('[data-dialog-open]');
    if (opener) {
      openDialog(opener.getAttribute('data-dialog-open'));
      return;
    }

    if (event.target.matches('[data-dialog-close]')) {
      closeDialog(event.target.closest('.modal-backdrop'));
      return;
    }

    if (event.target.classList.contains('modal-backdrop')) {
      closeDialog(event.target);
    }
  });

  document.addEventListener('keydown', function (event) {
    if (event.key !== 'Escape') return;
    document.querySelectorAll('.modal-backdrop:not([hidden])').forEach(closeDialog);
  });
})();
