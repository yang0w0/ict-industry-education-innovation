package config

import "testing"

func TestDecodeLoadModeValidation(t *testing.T) {
	defaultConfig, err := Load(writeTemp(t, validConfig))
	if err != nil {
		t.Fatal(err)
	}
	if defaultConfig.Routing.ServiceCurve.DecodeLoadMode != "" {
		t.Fatalf("unset mode must keep legacy scoring; got %q", defaultConfig.Routing.ServiceCurve.DecodeLoadMode)
	}
	for _, mode := range []string{"", "legacy", "shadow", "output_only", "typo"} {
		t.Run(mode, func(t *testing.T) {
			cfg, err := Load(writeTemp(t, validConfig+"\nrouting:\n  strategy: service_curve\n  service_curve:\n    decode_load_mode: \""+mode+"\"\n"))
			if mode == "typo" {
				if err == nil {
					t.Fatal("unknown mode accepted")
				}
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			if cfg.Routing.ServiceCurve.DecodeLoadMode != mode {
				t.Fatal("mode lost during load")
			}
		})
	}
	if _, err := Load(writeTemp(t, validConfig+"\nrouting:\n  strategy: weighted_cost\n  service_curve:\n    decode_load_mode: shadow\n")); err == nil {
		t.Fatal("shadow without service_curve accepted")
	}
}

func TestDecodeExposureTrainingValidation(t *testing.T) {
	cfg, err := Load(writeTemp(t, validConfig+"\nrouting:\n  strategy: service_curve\n  service_curve:\n    decode_exposure_training: true\n"))
	if err != nil {
		t.Fatal(err)
	}
	if !cfg.Routing.ServiceCurve.DecodeExposureTraining {
		t.Fatal("decode exposure training flag lost")
	}
	if _, err := Load(writeTemp(t, validConfig+"\nrouting:\n  strategy: weighted_cost\n  service_curve:\n    decode_exposure_training: true\n")); err == nil {
		t.Fatal("decode exposure training without service_curve accepted")
	}
}
