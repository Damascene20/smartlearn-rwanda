
document.addEventListener("DOMContentLoaded", function () {
    console.log("SmartLearn Rwanda is ready!");

    // Mobile navigation toggle
    const menuToggle = document.querySelector(".menu-toggle");
    const navbarMenu = document.querySelector(".navbar-menu");

    if (menuToggle && navbarMenu) {
        menuToggle.addEventListener("click", function () {
            navbarMenu.classList.toggle("active");
        });
    }

    // Close mobile menu after clicking a link
    document.querySelectorAll(".navbar-menu a").forEach(function (link) {
        link.addEventListener("click", function () {
            if (navbarMenu) {
                navbarMenu.classList.remove("active");
            }
        });
    });

    // Automatically hide flash messages after 5 seconds
    document.querySelectorAll(".alert").forEach(function (alert) {
        setTimeout(function () {
            alert.style.transition = "opacity 0.5s ease";
            alert.style.opacity = "0";

            setTimeout(function () {
                alert.remove();
            }, 500);
        }, 5000);
    });
});
