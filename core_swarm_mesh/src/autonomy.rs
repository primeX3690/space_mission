//! Autonomy mode transition rule (mirrors mesh_ref.autonomy.AutonomyController.update, staging omitted).

/// Operating mode.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    /// Ground contact fresh.
    Nominal,
    /// Ground lost, inside signed policy limits.
    Autonomous,
    /// Policy expired / budget exhausted / critical fault.
    Safe,
    /// Ground returned, staged command handling.
    Handover,
}

/// Actions that stay allowed in SAFE mode.
pub const MIN_SAFE_ACTIONS: [&str; 4] = ["maintain_attitude", "maintain_power_positive", "emit_beacon", "store_critical_data"];

/// Pure transition function. `autonomous_elapsed_s` is time since the autonomous episode began.
#[allow(clippy::too_many_arguments)]
pub fn next_mode(
    cur: Mode,
    ground_lost: bool,
    policy_valid: bool,
    autonomous_elapsed_s: f64,
    max_autonomous_s: f64,
    critical_fault: bool,
    staged_pending: bool,
    safe_ops_active: bool,
) -> Mode {
    if critical_fault {
        return Mode::Safe;
    }
    // A NEW autonomous episode (from NOMINAL/HANDOVER) starts at zero elapsed time, as in the Python reference.
    let autonomous_elapsed_s = if matches!(cur, Mode::Nominal | Mode::Handover) { 0.0 } else { autonomous_elapsed_s };
    if !ground_lost {
        return match cur {
            Mode::Autonomous | Mode::Safe => Mode::Handover,
            Mode::Handover if !staged_pending && !safe_ops_active => Mode::Nominal,
            m => m,
        };
    }
    let mut m = match cur {
        Mode::Nominal | Mode::Handover => Mode::Autonomous,
        m => m,
    };
    if m == Mode::Autonomous && (!policy_valid || autonomous_elapsed_s > max_autonomous_s) {
        m = Mode::Safe;
    }
    m
}

/// True if `action` is part of the minimum safe set.
pub fn allowed_in_safe(action: &str) -> bool {
    MIN_SAFE_ACTIONS.contains(&action)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ground_loss_then_return_is_staged() {
        let m = next_mode(Mode::Nominal, true, true, 0.0, 100.0, false, false, false);
        assert_eq!(m, Mode::Autonomous);
        let m = next_mode(m, false, true, 0.0, 100.0, false, false, false);
        assert_eq!(m, Mode::Handover);
        assert_eq!(next_mode(m, false, true, 0.0, 100.0, false, false, true), Mode::Handover);
        assert_eq!(next_mode(m, false, true, 0.0, 100.0, false, false, false), Mode::Nominal);
    }

    #[test]
    fn bounded_autonomy_goes_safe() {
        assert_eq!(next_mode(Mode::Autonomous, true, true, 200.0, 100.0, false, false, false), Mode::Safe);
        assert_eq!(next_mode(Mode::Autonomous, true, false, 1.0, 100.0, false, false, false), Mode::Safe);
        assert!(allowed_in_safe("emit_beacon") && !allowed_in_safe("run_payload_task"));
    }
}
